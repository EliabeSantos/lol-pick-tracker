//! LoL Pick Tracker desktop shell (Tauri 2).
//!
//! Responsibilities:
//! * own the window and the frontend assets;
//! * own the Python core child process (`core_process`);
//! * expose `core_request` / `core_status` commands used by the React UI.

#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod core_process;

use core_process::{CoreHandle, CoreStatus};
use serde_json::Value;
use tauri::Manager;

#[tauri::command]
async fn core_request(
    state: tauri::State<'_, CoreHandle>,
    method: String,
    payload: Value,
) -> Result<Value, String> {
    let handle = state.inner().clone();
    tauri::async_runtime::spawn_blocking(move || handle.request(&method, payload))
        .await
        .map_err(|error| format!("core task failed: {error}"))?
}

#[tauri::command]
fn core_status(state: tauri::State<'_, CoreHandle>) -> CoreStatus {
    state.status()
}

fn main() {
    let app = tauri::Builder::default()
        .setup(|app| {
            app.manage(CoreHandle::spawn());
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![core_request, core_status])
        .build(tauri::generate_context!())
        .expect("error while building LoL Pick Tracker");

    app.run(|app_handle, event| {
        if matches!(event, tauri::RunEvent::Exit) {
            if let Some(core) = app_handle.try_state::<CoreHandle>() {
                core.shutdown();
            }
        }
    });
}
