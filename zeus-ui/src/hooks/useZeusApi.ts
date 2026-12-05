import { useMemo } from "react";
import { apiRequest } from "../services/api";
import { invoke } from "@tauri-apps/api/core";

export function useZeusApi() {
  const api = useMemo(() => ({
    async sendMessage(message: string, conversationId?: number) {
      const params = new URLSearchParams();
      params.set("message", message);
      if (conversationId) params.set("conversation_id", String(conversationId));
      return apiRequest(`/chat?${params.toString()}`, { method: "POST" });
    },

    async listConversations() {
      return apiRequest("/conversations");
    },

    async getMessages(conversationId: number) {
      return apiRequest(`/conversations/${conversationId}/messages`);
    },

    async createConversation(title?: string) {
      const params = new URLSearchParams();
      if (title) params.set("title", title);
      return apiRequest(`/conversations?${params.toString()}`, { method: "POST" });
    },

    async listPermissions() {
      return apiRequest("/permissions");
    },

    async grantPermission(capability: string) {
      return apiRequest(`/permissions/${capability}/grant`, { method: "POST" });
    },

    async denyPermission(capability: string) {
      return apiRequest(`/permissions/${capability}/deny`, { method: "POST" });
    },

    async checkPermission(capability: string) {
      return apiRequest(`/permissions/${capability}/check`);
    },

    async getMood() {
      return apiRequest("/mood");
    },

    async setMood(mood: string) {
      return apiRequest("/mood", { method: "POST", body: JSON.stringify({ mood }) });
    },

    async executeAutomation(tool: string, params: Record<string, any> = {}) {
      const qs = new URLSearchParams();
      qs.set("tool", tool);
      return apiRequest(`/automation/execute?${qs.toString()}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(params),
      });
    },

    async captureContext() {
      return apiRequest("/context/all");
    },

    async captureScreen(monitor?: number) {
      const qs = new URLSearchParams();
      if (monitor !== undefined) qs.set("monitor", String(monitor));
      return apiRequest(`/context/screen?${qs.toString()}`);
    },

    async getActiveWindow() {
      return apiRequest("/context/window");
    },

    async getClipboard() {
      return apiRequest("/context/clipboard");
    },

    async setClipboard(text: string) {
      return apiRequest("/context/clipboard", {
        method: "POST",
        body: JSON.stringify({ text }),
      });
    },

    async getClipboardHistory(limit?: number) {
      const qs = new URLSearchParams();
      if (limit !== undefined) qs.set("limit", String(limit));
      return apiRequest(`/context/clipboard/history?${qs.toString()}`);
    },

    async listModels() {
      return apiRequest("/models");
    },

    async getSystemStats() {
      return apiRequest("/system/stats");
    },

    async sidecarStatus() {
      return invoke("sidecar_status");
    },

    async sidecarSpawn() {
      return invoke("sidecar_spawn");
    },

    async sidecarStop() {
      return invoke("sidecar_stop");
    },

    async backendHealth() {
      return invoke("backend_health");
    },
  }), []);

  return api;
}
