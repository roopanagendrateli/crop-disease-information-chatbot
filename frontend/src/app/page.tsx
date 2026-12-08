"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  Loader2,
  MapPin,
  Send,
  Sprout,
  Stethoscope,
  Trash2,
} from "lucide-react";
import AdvisoryCard from "@/components/AdvisoryCard";
import {
  DEFAULT_CROPS,
  DEFAULT_DISTRICTS,
  DEFAULT_GROWTH_STAGES,
  QUICK_PROMPTS,
} from "@/lib/constants";
import { ChatResponsePayload, ChatTurn, CropOption } from "@/types/chat";

const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://localhost:8000";

export default function HomePage() {
  const [districts, setDistricts] = useState<string[]>(DEFAULT_DISTRICTS);
  const [crops, setCrops] = useState<CropOption[]>(DEFAULT_CROPS);
  const [stages, setStages] = useState<string[]>(DEFAULT_GROWTH_STAGES);

  const [district, setDistrict] = useState<string>("Bengaluru Urban");
  const [crop, setCrop] = useState<string>("ragi");
  const [growthStage, setGrowthStage] = useState<string>("vegetative");

  const [input, setInput] = useState<string>("");
  const [messages, setMessages] = useState<ChatTurn[]>([]);
  const [loading, setLoading] = useState<boolean>(false);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);

  const bottomRef = useRef<HTMLDivElement | null>(null);

  // Hydrate district/crop/stage options from backend /api/meta if reachable
  useEffect(() => {
    let active = true;
    fetch(`${API_BASE}/api/meta`)
      .then((r) => (r.ok ? r.json() : null))
      .then((meta) => {
        if (!active || !meta) return;
        if (Array.isArray(meta.districts) && meta.districts.length > 0) {
          setDistricts(meta.districts);
        }
        if (Array.isArray(meta.crops) && meta.crops.length > 0) {
          setCrops(meta.crops);
        }
        if (Array.isArray(meta.growth_stages) && meta.growth_stages.length > 0) {
          setStages(meta.growth_stages);
        }
      })
      .catch(() => {
        // Keep built-in Karnataka defaults silently on cold start
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  async function sendMessage(textOverride?: string) {
    const trimmed = (textOverride ?? input).trim();
    if (!trimmed || loading) return;

    setErrorBanner(null);
    if (!textOverride) setInput("");

    const userTurn: ChatTurn = {
      id: `${Date.now()}-u`,
      role: "user",
      content: trimmed,
      timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
    };

    const historyForApi = messages.slice(-6).map((m) => ({
      role: m.role,
      content: m.content,
    }));

    setMessages((prev) => [...prev, userTurn]);
    setLoading(true);

    try {
      const resp = await fetch(`${API_BASE}/api/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message: trimmed,
          district,
          crop,
          growth_stage: growthStage,
          history: historyForApi,
        }),
      });

      if (!resp.ok) {
        const errBody = await resp.json().catch(() => ({}));
        throw new Error(errBody.detail || `Server returned HTTP ${resp.status}`);
      }

      const payload: ChatResponsePayload = await resp.json();
      const summaryText =
        payload.plain_text ||
        payload.likely_issues.map((i) => i.name).join(", ") ||
        "Advisory generated.";

      const botTurn: ChatTurn = {
        id: `${Date.now()}-a`,
        role: "assistant",
        content: summaryText,
        timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
        payload,
      };
      setMessages((prev) => [...prev, botTurn]);
    } catch (err) {
      const msg =
        err instanceof Error
          ? err.message
          : "Unable to reach the advisory server. Please try again.";
      setErrorBanner(msg);
      setMessages((prev) => [
        ...prev,
        {
          id: `${Date.now()}-e`,
          role: "assistant",
          content: msg,
          timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
          isError: true,
        },
      ]);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen flex flex-col bg-[#f4f7f2] text-[#14281d]">
      {/* Header */}
      <header className="bg-[#1b6b3a] text-white shadow-sm">
        <div className="mx-auto max-w-4xl px-4 py-3.5 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="h-10 w-10 rounded-xl bg-white/15 flex items-center justify-center shrink-0">
              <Sprout className="h-6 w-6 text-emerald-100" />
            </div>
            <div>
              <h1 className="text-base sm:text-lg font-bold leading-tight">
                Karnataka Crop Disease Advisory
              </h1>
              <p className="text-xs text-emerald-100">
                Sourced ICAR / PPQS / TNAU Guidance + Live Open-Meteo Weather
              </p>
            </div>
          </div>

          {messages.length > 0 && (
            <button
              type="button"
              onClick={() => {
                setMessages([]);
                setErrorBanner(null);
              }}
              className="inline-flex items-center gap-1.5 rounded-lg bg-white/15 hover:bg-white/25 px-3 py-1.5 text-xs font-semibold transition cursor-pointer"
            >
              <Trash2 className="h-3.5 w-3.5" />
              <span>Clear</span>
            </button>
          )}
        </div>

        {/* Disclaimer Banner */}
        <div className="bg-[#134e2a] border-t border-emerald-700/60">
          <div className="mx-auto max-w-4xl px-4 py-1.5 text-[11px] sm:text-xs text-emerald-50 flex flex-wrap items-center justify-between gap-2">
            <span>
              Advisory is for guidance only. Confirm chemicals & dosages with your local KVK / Agriculture Officer.
            </span>
            <span className="font-semibold text-amber-200">
              Emergency: 112 • Poison Helpline: 1800-116-117
            </span>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 mx-auto w-full max-w-4xl px-3 sm:px-4 py-4 flex flex-col gap-3">
        {/* Context Selectors */}
        <section
          aria-label="Farm context selectors"
          className="rounded-2xl border border-emerald-200 bg-white p-3.5 shadow-xs grid grid-cols-1 sm:grid-cols-3 gap-3"
        >
          <div>
            <label
              htmlFor="district-select"
              className="flex items-center gap-1 text-xs font-bold text-emerald-900 mb-1"
            >
              <MapPin className="h-3.5 w-3.5 text-emerald-700" />
              Karnataka District
            </label>
            <select
              id="district-select"
              value={district}
              onChange={(e) => setDistrict(e.target.value)}
              className="w-full rounded-xl border border-slate-300 bg-slate-50 px-3 py-2 text-sm font-medium focus:border-emerald-600 focus:outline-none"
            >
              {districts.map((d) => (
                <option key={d} value={d}>
                  {d}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="crop-select"
              className="flex items-center gap-1 text-xs font-bold text-emerald-900 mb-1"
            >
              <Sprout className="h-3.5 w-3.5 text-emerald-700" />
              Crop
            </label>
            <select
              id="crop-select"
              value={crop}
              onChange={(e) => setCrop(e.target.value)}
              className="w-full rounded-xl border border-slate-300 bg-slate-50 px-3 py-2 text-sm font-medium focus:border-emerald-600 focus:outline-none"
            >
              {crops.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.label}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="stage-select"
              className="flex items-center gap-1 text-xs font-bold text-emerald-900 mb-1"
            >
              <Stethoscope className="h-3.5 w-3.5 text-emerald-700" />
              Growth Stage
            </label>
            <select
              id="stage-select"
              value={growthStage}
              onChange={(e) => setGrowthStage(e.target.value)}
              className="w-full rounded-xl border border-slate-300 bg-slate-50 px-3 py-2 text-sm font-medium capitalize focus:border-emerald-600 focus:outline-none"
            >
              {stages.map((s) => (
                <option key={s} value={s} className="capitalize">
                  {s}
                </option>
              ))}
            </select>
          </div>
        </section>

        {/* Error Banner */}
        {errorBanner && (
          <div className="rounded-xl border border-red-300 bg-red-50 px-3.5 py-2.5 text-xs sm:text-sm text-red-800 flex items-center gap-2">
            <AlertCircle className="h-4 w-4 shrink-0 text-red-600" />
            <span>{errorBanner}</span>
          </div>
        )}

        {/* Chat Window */}
        <section className="flex-1 rounded-2xl border border-emerald-200 bg-white/80 p-3 sm:p-4 shadow-xs flex flex-col min-h-[380px] max-h-[62vh] overflow-y-auto space-y-4">
          {messages.length === 0 ? (
            <div className="my-auto text-center max-w-lg mx-auto py-8 space-y-4">
              <div className="mx-auto h-12 w-12 rounded-2xl bg-emerald-100 text-emerald-700 flex items-center justify-center">
                <Sprout className="h-6 w-6" />
              </div>
              <div className="space-y-1">
                <h2 className="text-base sm:text-lg font-bold text-emerald-950">
                  Describe the symptoms in your field
                </h2>
                <p className="text-xs sm:text-sm text-slate-600">
                  Selected:{" "}
                  <span className="font-semibold text-emerald-900">{district}</span> •{" "}
                  <span className="font-semibold text-emerald-900 capitalize">{crop}</span> •{" "}
                  <span className="font-semibold text-emerald-900 capitalize">{growthStage}</span>
                </p>
              </div>
              <div className="flex flex-wrap justify-center gap-2">
                {QUICK_PROMPTS.map((q) => (
                  <button
                    key={q}
                    type="button"
                    onClick={() => sendMessage(q)}
                    className="rounded-full border border-emerald-300 bg-emerald-50 px-3.5 py-1.5 text-xs font-semibold text-emerald-900 hover:bg-emerald-100 transition cursor-pointer"
                  >
                    {q}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((turn) => (
              <div
                key={turn.id}
                className={`flex flex-col ${
                  turn.role === "user" ? "items-end" : "items-start"
                }`}
              >
                {turn.role === "user" ? (
                  <div className="max-w-[85%] rounded-2xl rounded-br-xs bg-[#1b6b3a] px-4 py-2.5 text-sm text-white shadow-xs">
                    <p className="whitespace-pre-wrap">{turn.content}</p>
                    <span className="block text-[10px] text-emerald-100/80 mt-1 text-right">
                      {turn.timestamp}
                    </span>
                  </div>
                ) : turn.isError ? (
                  <div className="max-w-[95%] rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-900">
                    {turn.content}
                  </div>
                ) : turn.payload ? (
                  <div className="w-full">
                    <AdvisoryCard data={turn.payload} />
                    <span className="block text-[10px] text-slate-400 mt-1 ml-1">
                      {turn.timestamp}
                    </span>
                  </div>
                ) : null}
              </div>
            ))
          )}

          {loading && (
            <div className="flex items-center gap-2.5 self-start rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs sm:text-sm text-emerald-900">
              <Loader2 className="h-4 w-4 animate-spin text-emerald-700" />
              <span>
                Checking safety, retrieving official sources, and fetching live {district} weather...
              </span>
            </div>
          )}
          <div ref={bottomRef} />
        </section>

        {/* Quick Prompts (compact bar when conversation active) + Input Form */}
        <section className="space-y-2">
          {messages.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {QUICK_PROMPTS.map((q) => (
                <button
                  key={q}
                  type="button"
                  disabled={loading}
                  onClick={() => sendMessage(q)}
                  className="rounded-full border border-emerald-200 bg-white px-3 py-1 text-[11px] font-medium text-emerald-900 hover:bg-emerald-50 disabled:opacity-50 transition cursor-pointer"
                >
                  {q}
                </button>
              ))}
            </div>
          )}

          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendMessage();
            }}
            className="flex items-center gap-2 rounded-2xl border border-emerald-300 bg-white p-2 shadow-xs focus-within:ring-2 focus-within:ring-emerald-600/30"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder={`Describe symptoms on ${crop} (text only)...`}
              disabled={loading}
              maxLength={1500}
              className="flex-1 bg-transparent px-2.5 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none"
            />
            <button
              type="submit"
              disabled={loading || !input.trim()}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#1b6b3a] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#134e2a] disabled:opacity-45 transition cursor-pointer"
            >
              <Send className="h-4 w-4" />
              <span className="hidden sm:inline">Send</span>
            </button>
          </form>
        </section>
      </main>
    </div>
  );
}
