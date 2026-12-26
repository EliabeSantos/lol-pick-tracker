//! LoL Pick Tracker desktop shell (Tauri 2).
//!
//! Responsibilities:
//! * own the window and the frontend assets;
//! * own the Python core child process (`core_process`);
//! * keep the app (and the core) alive in the system tray after the window
//!   is closed, with a tray menu to reopen or fully quit;
//! * expose `core_request` / `core_status` commands used by the React UI.

#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod core_process;

use std::sync::atomic::{AtomicBool, Ordering};

use core_process::{CoreHandle, CoreStatus};
use serde_json::Value;
use tauri::menu::{Menu, MenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::{Manager, WindowEvent};

/// Set right before a real quit (tray menu). While false, closing the window
/// only hides it so the app and the core keep running in the tray.
static QUITTING: AtomicBool = AtomicBool::new(false);

const TRAY_OPEN_ID: &str = "tray-open";
const TRAY_QUIT_ID: &str = "tray-quit";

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

fn show_main_window(app: &tauri::AppHandle) {
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.show();
        let _ = window.unminimize();
        let _ = window.set_focus();
    }
}

fn build_tray(app: &tauri::App) -> tauri::Result<()> {
    let open_item = MenuItem::with_id(
        app,
        TRAY_OPEN_ID,
        "Open LoL Pick Tracker",
        true,
        None::<&str>,
    )?;
    let quit_item = MenuItem::with_id(
        app,
        TRAY_QUIT_ID,
        "Quit LoL Pick Tracker",
        true,
        None::<&str>,
    )?;
    let menu = Menu::with_items(app, &[&open_item, &quit_item])?;

    let mut builder = TrayIconBuilder::new()
        .tooltip("LoL Pick Tracker")
        .menu(&menu)
        // Left click reopens the window; the menu stays on right click.
        .show_menu_on_left_click(false)
        .on_tray_icon_event(|tray, event| {
            if let TrayIconEvent::Click {
                button: MouseButton::Left,
                button_state: MouseButtonState::Up,
                ..
            } = event
            {
                show_main_window(tray.app_handle());
            }
        });

    if let Some(icon) = app.default_window_icon() {
        builder = builder.icon(icon.clone());
    }

    builder.build(app)?;
    Ok(())
}

fn main() {
    let app = tauri::Builder::default()
        .plugin(tauri_plugin_process::init())
        .plugin(tauri_plugin_updater::Builder::new().build())
        .setup(|app| {
            app.manage(CoreHandle::spawn());
            build_tray(app)?;
            Ok(())
        })
        .on_menu_event(|app, event| match event.id().as_ref() {
            TRAY_OPEN_ID => show_main_window(app),
            TRAY_QUIT_ID => {
                QUITTING.store(true, Ordering::SeqCst);
                // Runs RunEvent::Exit, which shuts the Python core down.
                app.exit(0);
            }
            _ => {}
        })
        .on_window_event(|window, event| {
            if let WindowEvent::CloseRequested { api, .. } = event {
                if !QUITTING.load(Ordering::SeqCst) {
                    // Top-bar close button: hide to the tray instead of exiting.
                    api.prevent_close();
                    let _ = window.hide();
                }
            }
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
