use tauri::{AppHandle, Manager};

#[tauri::command]
pub fn focus_window(app: AppHandle) {
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.set_focus();
        let _ = window.show();
    }
}
