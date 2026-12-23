//! Manages the Python core as a child process and speaks NDJSON over its
//! stdin/stdout.
//!
//! Protocol (see `core/src/pick_tracker/ipc/protocol.py`):
//!
//! * request:  `{"type":"request","id":"…","method":"…","payload":{…}}`
//! * response: `{"type":"response","id":"…","ok":true,"result":…}`
//! * event:    `{"type":"event","event":"…","payload":{…}}` (reserved)
//!
//! stdout of the child carries only protocol messages; its stderr is inherited
//! so diagnostics keep flowing to our own stderr.

use std::collections::VecDeque;
use std::io::{BufRead, BufReader, Read, Write};
use std::path::{Path, PathBuf};
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, Condvar, Mutex};
use std::thread;
use std::time::{Duration, Instant};

use serde::Serialize;
use serde_json::{json, Value};

const RESPONSE_TIMEOUT: Duration = Duration::from_secs(10);
const MAX_QUEUED_LINES: usize = 512;
const MAX_RECORDED_EVENTS: usize = 64;

/// Diagnostic line on stderr (mirrors the Python core's JSON logging).
fn diag(level: &str, msg: &str, extra: Value) {
    eprintln!(
        "{}",
        json!({ "level": level, "target": "tauri.core_process", "msg": msg, "extra": extra })
    );
}

#[derive(Default)]
struct Queue {
    lines: VecDeque<String>,
    events: Vec<Value>,
    closed: bool,
}

struct Shared {
    queue: Mutex<Queue>,
    changed: Condvar,
}

struct Live {
    stdin: Mutex<ChildStdin>,
    child: Mutex<Child>,
    next_id: AtomicU64,
    description: String,
}

struct Inner {
    live: Option<Live>,
    failure: Option<String>,
    shared: Arc<Shared>,
}

/// Handle to the core process. Cheap to clone; safe to share across commands.
#[derive(Clone)]
pub struct CoreHandle {
    inner: Arc<Inner>,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct CoreStatus {
    pub running: bool,
    pub description: String,
    pub error: Option<String>,
    pub pid: Option<u32>,
    pub recorded_events: usize,
}

enum Message {
    Response(String),
    Event,
}

fn classify(line: &str) -> Option<Message> {
    let value: Value = serde_json::from_str(line).ok()?;
    match value.get("type")?.as_str()? {
        "response" => Some(Message::Response(value.get("id")?.as_str()?.to_string())),
        "event" => Some(Message::Event),
        _ => None,
    }
}

impl CoreHandle {
    /// Spawn the core; on failure return a handle that reports the error
    /// instead of panicking, so the UI can still open and show diagnostics.
    pub fn spawn() -> CoreHandle {
        match try_spawn() {
            Ok(handle) => handle,
            Err(error) => {
                diag("ERROR", "core failed to start", json!({ "error": error }));
                CoreHandle {
                    inner: Arc::new(Inner {
                        live: None,
                        failure: Some(error),
                        shared: Arc::new(Shared {
                            queue: Mutex::new(Queue::default()),
                            changed: Condvar::new(),
                        }),
                    }),
                }
            }
        }
    }

    /// Send a request and wait for the correlated response.
    pub fn request(&self, method: &str, payload: Value) -> Result<Value, String> {
        let live = self.inner.live.as_ref().ok_or_else(|| {
            self.inner
                .failure
                .clone()
                .unwrap_or_else(|| "core process is not running".to_string())
        })?;

        let id = format!("req-{}", live.next_id.fetch_add(1, Ordering::SeqCst));
        let message = json!({ "type": "request", "id": id, "method": method, "payload": payload });

        {
            let mut stdin = live
                .stdin
                .lock()
                .map_err(|_| "core stdin lock is poisoned".to_string())?;
            stdin
                .write_all(message.to_string().as_bytes())
                .map_err(|error| format!("failed to write to core: {error}"))?;
            stdin
                .write_all(b"\n")
                .map_err(|error| format!("failed to write to core: {error}"))?;
            stdin
                .flush()
                .map_err(|error| format!("failed to flush core stdin: {error}"))?;
        }

        let deadline = Instant::now() + RESPONSE_TIMEOUT;
        let mut queue = self
            .inner
            .shared
            .queue
            .lock()
            .map_err(|_| "core queue lock is poisoned".to_string())?;

        loop {
            let mut matched: Option<usize> = None;
            let mut event_indexes: Vec<usize> = Vec::new();
            for (index, line) in queue.lines.iter().enumerate() {
                match classify(line) {
                    Some(Message::Event) => event_indexes.push(index),
                    Some(Message::Response(response_id)) if response_id == id => {
                        matched = Some(index);
                        break;
                    }
                    _ => {}
                }
            }

            if !event_indexes.is_empty() {
                let shift = event_indexes.len(); // all collected events precede `matched`
                for index in event_indexes.iter().rev() {
                    if let Some(line) = queue.lines.remove(*index) {
                        record_event(&mut queue.events, line);
                    }
                }
                if let Some(index) = matched {
                    matched = Some(index - shift);
                }
            }

            if let Some(index) = matched {
                let line = queue
                    .lines
                    .remove(index)
                    .ok_or_else(|| "core response disappeared".to_string())?;
                drop(queue);
                return decode_response(&line);
            }

            if queue.closed {
                return Err("core process exited before responding".to_string());
            }

            let now = Instant::now();
            if now >= deadline {
                return Err(format!(
                    "timed out waiting for the core response ({method})"
                ));
            }
            let (guard, _) = self
                .inner
                .shared
                .changed
                .wait_timeout(queue, deadline - now)
                .map_err(|_| "core queue lock is poisoned".to_string())?;
            queue = guard;
        }
    }

    pub fn status(&self) -> CoreStatus {
        match &self.inner.live {
            Some(live) => {
                let pid = live.child.lock().ok().map(|child| child.id());
                let recorded_events = self
                    .inner
                    .shared
                    .queue
                    .lock()
                    .map(|queue| queue.events.len())
                    .unwrap_or(0);
                CoreStatus {
                    running: true,
                    description: live.description.clone(),
                    error: None,
                    pid,
                    recorded_events,
                }
            }
            None => CoreStatus {
                running: false,
                description: "unavailable".to_string(),
                error: self.inner.failure.clone(),
                pid: None,
                recorded_events: 0,
            },
        }
    }

    /// Stop the private worker before the desktop process exits.
    pub fn shutdown(&self) {
        if let Some(live) = &self.inner.live {
            if let Ok(mut child) = live.child.lock() {
                let _ = child.kill();
                let _ = child.wait();
            }
        }
    }
}

impl Drop for Inner {
    fn drop(&mut self) {
        // Do not leave an orphaned Python process behind.
        if let Some(live) = &self.live {
            if let Ok(mut child) = live.child.lock() {
                let _ = child.kill();
                let _ = child.wait();
            }
        }
    }
}

fn record_event(events: &mut Vec<Value>, line: String) {
    if let Ok(value) = serde_json::from_str::<Value>(&line) {
        events.push(value);
        let overflow = events.len().saturating_sub(MAX_RECORDED_EVENTS);
        if overflow > 0 {
            events.drain(..overflow);
        }
    }
}

fn decode_response(line: &str) -> Result<Value, String> {
    let parsed: Value = serde_json::from_str(line)
        .map_err(|error| format!("core sent a malformed response: {error}"))?;
    if parsed.get("ok") == Some(&Value::Bool(false)) {
        let error = parsed.get("error").cloned().unwrap_or(Value::Null);
        let code = error
            .get("code")
            .and_then(Value::as_str)
            .unwrap_or("core_error");
        let message = error
            .get("message")
            .and_then(Value::as_str)
            .unwrap_or("unknown core error");
        return Err(format!("{code}: {message}"));
    }
    Ok(parsed.get("result").cloned().unwrap_or(Value::Null))
}

// ---------------------------------------------------------------------------
// Process discovery / spawning
// ---------------------------------------------------------------------------

struct CommandSpec {
    program: String,
    args: Vec<String>,
    env: Vec<(String, String)>,
    description: String,
    use_shell: bool,
}

fn try_spawn() -> Result<CoreHandle, String> {
    let spec = resolve_command()?;

    let mut command = if spec.use_shell {
        if cfg!(windows) {
            let mut command = Command::new("cmd");
            command.arg("/C").arg(&spec.program);
            command
        } else {
            let mut command = Command::new("sh");
            command.arg("-c").arg(&spec.program);
            command
        }
    } else {
        let mut command = Command::new(&spec.program);
        command.args(&spec.args);
        for (key, value) in &spec.env {
            command.env(key, value);
        }
        command
    };

    command
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::inherit());

    // The core is a private IPC worker. Do not open a console window for it
    // when the desktop app is launched from Explorer.
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(0x0800_0000); // CREATE_NO_WINDOW
    }

    let mut child = command
        .spawn()
        .map_err(|error| format!("failed to spawn core ({}): {error}", spec.description))?;
    let stdout = child.stdout.take().ok_or("core stdout is missing")?;
    let stdin = child.stdin.take().ok_or("core stdin is missing")?;

    let shared = Arc::new(Shared {
        queue: Mutex::new(Queue::default()),
        changed: Condvar::new(),
    });
    spawn_reader(stdout, Arc::clone(&shared));

    diag(
        "INFO",
        "core started",
        json!({ "description": spec.description, "pid": child.id() }),
    );

    Ok(CoreHandle {
        inner: Arc::new(Inner {
            live: Some(Live {
                stdin: Mutex::new(stdin),
                child: Mutex::new(child),
                next_id: AtomicU64::new(0),
                description: spec.description,
            }),
            failure: None,
            shared,
        }),
    })
}

fn spawn_reader<R: Read + Send + 'static>(stdout: R, shared: Arc<Shared>) {
    thread::spawn(move || {
        let reader = BufReader::new(stdout);
        for line in reader.lines() {
            match line {
                Ok(text) => {
                    let mut queue = shared
                        .queue
                        .lock()
                        .unwrap_or_else(|poisoned| poisoned.into_inner());
                    if queue.lines.len() < MAX_QUEUED_LINES {
                        queue.lines.push_back(text);
                    }
                    shared.changed.notify_all();
                }
                Err(_) => break,
            }
        }
        let mut queue = shared
            .queue
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner());
        queue.closed = true;
        shared.changed.notify_all();
    });
}

/// Resolve how to start the core:
///
/// 1. `PICK_TRACKER_CORE_CMD` — arbitrary shell command (escape hatch);
/// 2. `pick-tracker-core[.exe]` next to the app binary (packaged builds);
/// 3. repository checkout — run `python -m pick_tracker` with the local
///    virtualenv and `PYTHONPATH=core/src` (development builds).
fn resolve_command() -> Result<CommandSpec, String> {
    if let Ok(command) = std::env::var("PICK_TRACKER_CORE_CMD") {
        if !command.trim().is_empty() {
            return Ok(CommandSpec {
                program: command,
                args: Vec::new(),
                env: Vec::new(),
                description: "PICK_TRACKER_CORE_CMD".to_string(),
                use_shell: true,
            });
        }
    }

    if let Some(executable) = bundled_core_path() {
        return Ok(CommandSpec {
            program: executable.to_string_lossy().to_string(),
            args: Vec::new(),
            env: Vec::new(),
            description: format!("bundled core ({})", executable.display()),
            use_shell: false,
        });
    }

    let repo_root = current_exe_dir()
        .and_then(|dir| find_repo_root(&dir))
        .or_else(|| {
            std::env::current_dir()
                .ok()
                .and_then(|dir| find_repo_root(&dir))
        });

    if let Some(root) = repo_root {
        let python = resolve_python(&root);
        return Ok(CommandSpec {
            program: python,
            args: vec!["-m".to_string(), "pick_tracker".to_string()],
            env: vec![
                (
                    "PYTHONPATH".to_string(),
                    root.join("core").join("src").to_string_lossy().to_string(),
                ),
                ("PYTHONUNBUFFERED".to_string(), "1".to_string()),
            ],
            description: format!("development core at {}", root.display()),
            use_shell: false,
        });
    }

    Err(
        "could not locate the Python core: set PICK_TRACKER_CORE_CMD, run from the repository \
         checkout, or ship a pick-tracker-core executable next to the application binary"
            .to_string(),
    )
}

fn current_exe_dir() -> Option<PathBuf> {
    std::env::current_exe()
        .ok()
        .and_then(|path| path.parent().map(Path::to_path_buf))
}

fn bundled_core_path() -> Option<PathBuf> {
    let dir = current_exe_dir()?;
    let names: &[&str] = if cfg!(all(windows, target_arch = "x86_64")) {
        &[
            "pick-tracker-core-x86_64-pc-windows-msvc.exe",
            "pick-tracker-core.exe",
        ]
    } else if cfg!(windows) {
        &["pick-tracker-core.exe"]
    } else {
        &["pick-tracker-core"]
    };
    names
        .iter()
        .map(|name| dir.join(name))
        .find(|candidate| candidate.exists())
}

fn find_repo_root(start: &Path) -> Option<PathBuf> {
    let mut current = Some(start);
    while let Some(dir) = current {
        if dir
            .join("core")
            .join("src")
            .join("pick_tracker")
            .join("__init__.py")
            .exists()
        {
            return Some(dir.to_path_buf());
        }
        current = dir.parent();
    }
    None
}

fn resolve_python(repo_root: &Path) -> String {
    if let Ok(python) = std::env::var("PICK_TRACKER_PYTHON") {
        return python;
    }
    let candidates: &[&str] = if cfg!(windows) {
        &[".venv\\Scripts\\python.exe", ".venv\\bin\\python.exe"]
    } else {
        &[".venv/bin/python"]
    };
    for candidate in candidates {
        let path = repo_root.join(candidate);
        if path.exists() {
            return path.to_string_lossy().to_string();
        }
    }
    if cfg!(windows) {
        "python".to_string()
    } else {
        "python3".to_string()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn classify_recognises_protocol_messages() {
        assert!(matches!(
            classify(r#"{"type":"response","id":"a","ok":true}"#),
            Some(Message::Response(id)) if id == "a"
        ));
        assert!(matches!(
            classify(r#"{"type":"event","event":"x"}"#),
            Some(Message::Event)
        ));
        assert!(classify(r#"{"type":"request","id":"a"}"#).is_none());
        assert!(classify("not json").is_none());
    }

    #[test]
    fn decode_success_returns_result() {
        let line = r#"{"type":"response","id":"1","ok":true,"result":{"status":"ok"}}"#;
        let value = decode_response(line).expect("valid response");
        assert_eq!(value.get("status"), Some(&Value::String("ok".to_string())));
    }

    #[test]
    fn decode_error_carries_code_and_message() {
        let line = r#"{"type":"response","id":"1","ok":false,
            "error":{"code":"invalid_params","message":"payload validation failed"}}"#;
        let error = decode_response(line).expect_err("error response");
        assert!(error.starts_with("invalid_params:"), "got: {error}");
        assert!(error.contains("payload validation failed"));
    }

    /// Full end-to-end check: Rust → stdin → Python core → stdout → Rust.
    #[test]
    fn core_ping_roundtrip() {
        let handle = CoreHandle::spawn();
        let status = handle.status();
        assert!(status.running, "core should be running: {:?}", status.error);

        let result = handle
            .request("system.ping", json!({}))
            .expect("core should answer system.ping");
        assert_eq!(result.get("status"), Some(&Value::String("ok".to_string())));
        assert_eq!(result.get("db_initialized"), Some(&Value::Bool(true)));

        // Empty database → zeros, never nulls.
        let overview = handle
            .request("stats.overview", json!({}))
            .expect("core should answer stats.overview");
        assert_eq!(overview.get("total_matches"), Some(&Value::from(0)));

        let unknown = handle
            .request("does.not.exist", json!({}))
            .expect_err("unknown method must fail");
        assert!(unknown.starts_with("method_not_found:"), "got: {unknown}");
    }
}
