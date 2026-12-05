import { apiRequest } from "../services/api";
import { invoke } from "@tauri-apps/api/core";

export function useZeusApi() {
  async function sendMessage(message: string, conversationId?: number) {
    const params = new URLSearchParams();
    params.set("message", message);
    if (conversationId) params.set("conversation_id", String(conversationId));
    return apiRequest(`/chat?${params.toString()}`, { method: "POST" });
  }

  async function listConversations() {
    return apiRequest("/conversations");
  }

  async function getMessages(conversationId: number) {
    return apiRequest(`/conversations/${conversationId}/messages`);
  }

  async function createConversation(title?: string) {
    const params = new URLSearchParams();
    if (title) params.set("title", title);
    return apiRequest(`/conversations?${params.toString()}`, { method: "POST" });
  }

  // Permissions
  async function listPermissions() {
    return apiRequest("/permissions");
  }

  async function grantPermission(capability: string) {
    return apiRequest(`/permissions/${capability}/grant`, { method: "POST" });
  }

  async function denyPermission(capability: string) {
    return apiRequest(`/permissions/${capability}/deny`, { method: "POST" });
  }

  async function checkPermission(capability: string) {
    return apiRequest(`/permissions/${capability}/check`);
  }

  // Mood
  async function getMood() {
    return apiRequest("/mood");
  }

  async function setMood(mood: string) {
    return apiRequest("/mood", { method: "POST", body: JSON.stringify({ mood }) });
  }

  // Automation
  async function executeAutomation(tool: string, params: Record<string, any> = {}) {
    const qs = new URLSearchParams();
    qs.set("tool", tool);
    return apiRequest(`/automation/execute?${qs.toString()}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(params),
    });
  }

  // Context
  async function captureContext() {
    return apiRequest("/context/all");
  }

  async function captureScreen(monitor?: number) {
    const qs = new URLSearchParams();
    if (monitor !== undefined) qs.set("monitor", String(monitor));
    return apiRequest(`/context/screen?${qs.toString()}`);
  }

  async function getActiveWindow() {
    return apiRequest("/context/window");
  }

  async function getClipboard() {
    return apiRequest("/context/clipboard");
  }

  async function setClipboard(text: string) {
    return apiRequest("/context/clipboard", {
      method: "POST",
      body: JSON.stringify({ text }),
    });
  }

  async function getClipboardHistory(limit?: number) {
    const qs = new URLSearchParams();
    if (limit !== undefined) qs.set("limit", String(limit));
    return apiRequest(`/context/clipboard/history?${qs.toString()}`);
  }

  // Models
  async function listModels() {
    return apiRequest("/models");
  }

  // Tauri sidecar commands
  async function sidecarStatus() {
    return invoke("sidecar_status");
  }

  async function sidecarSpawn() {
    return invoke("sidecar_spawn");
  }

  async function sidecarStop() {
    return invoke("sidecar_stop");
  }

  async function backendHealth() {
    return invoke("backend_health");
  }

  return {
    sendMessage,
    listConversations,
    getMessages,
    createConversation,
    listPermissions,
    grantPermission,
    denyPermission,
    checkPermission,
    getMood,
    setMood,
    executeAutomation,
    captureContext,
    captureScreen,
    getActiveWindow,
    getClipboard,
    setClipboard,
    getClipboardHistory,
    listModels,
    sidecarStatus,
    sidecarSpawn,
    sidecarStop,
    backendHealth,
  };
}
