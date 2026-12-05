use reqwest::blocking::Client;
use serde::{Deserialize, Serialize};

const BACKEND_BASE: &str = "http://127.0.0.1:8765";

#[derive(Debug, Serialize, Deserialize)]
pub struct ProxyRequest {
    pub method: String,
    pub path: String,
    pub body: Option<serde_json::Value>,
}

#[derive(Debug, Serialize, Deserialize)]
pub struct ProxyResponse {
    pub status: u16,
    pub body: serde_json::Value,
}

#[tauri::command]
pub fn api_proxy(request: ProxyRequest) -> Result<ProxyResponse, String> {
    let client = Client::builder()
        .timeout(std::time::Duration::from_secs(30))
        .build()
        .map_err(|e| e.to_string())?;

    let url = format!("{}{}", BACKEND_BASE, request.path);
    let req_builder = match request.method.as_str() {
        "GET" => client.get(&url),
        "POST" => client.post(&url),
        "PUT" => client.put(&url),
        "DELETE" => client.delete(&url),
        _ => return Err(format!("Unsupported method: {}", request.method)),
    };

    let req_builder = if let Some(body) = request.body {
        req_builder.json(&body)
    } else {
        req_builder
    };

    let resp = req_builder.send().map_err(|e| e.to_string())?;
    let status = resp.status().as_u16();

    let body: serde_json::Value = resp.json().unwrap_or(serde_json::json!({}));

    Ok(ProxyResponse { status, body })
}

#[tauri::command]
pub fn backend_health() -> Result<ProxyResponse, String> {
    let client = Client::builder()
        .timeout(std::time::Duration::from_secs(5))
        .build()
        .map_err(|e| e.to_string())?;

    let resp = client
        .get(format!("{}/health", BACKEND_BASE))
        .send()
        .map_err(|e| e.to_string())?;

    let status = resp.status().as_u16();
    let body: serde_json::Value = resp.json().unwrap_or(serde_json::json!({}));

    Ok(ProxyResponse { status, body })
}
