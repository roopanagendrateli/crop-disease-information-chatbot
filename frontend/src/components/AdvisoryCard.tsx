"use client";

import React, { useState } from "react";
import {
  AlertTriangle,
  BookOpen,
  CloudRain,
  ExternalLink,
  FlaskConical,
  HelpCircle,
  Leaf,
  Phone,
  ShieldAlert,
  Sprout,
} from "lucide-react";
import { ChatResponsePayload } from "@/types/chat";

interface AdvisoryCardProps {
  data: ChatResponsePayload;
  onFollowUpClick?: (text: string) => void;
}

type AdviceTab = "cultural" | "biological" | "chemical";

const CONFIDENCE_STYLES: Record<string, string> = {
  high: "bg-emerald-100 text-emerald-900 border-emerald-300",
  medium: "bg-amber-100 text-amber-900 border-amber-300",
  low: "bg-slate-100 text-slate-800 border-slate-300",
};

export default function AdvisoryCard({ data }: AdvisoryCardProps) {
  const [activeTab, setActiveTab] = useState<AdviceTab>("cultural");

  // Emergency Alert Card (Layer 1 safety match - static, high visibility red card)
  if (data.status === "emergency") {
    return (
      <div
        role="alert"
        className="rounded-2xl border-2 border-red-600 bg-red-50 p-4 sm:p-5 text-red-950 shadow-sm space-y-3"
      >
        <div className="flex items-center gap-2.5 text-red-800 font-bold text-base sm:text-lg">
          <AlertTriangle className="h-6 w-6 shrink-0 text-red-600" />
          <span>Emergency Safety Alert</span>
        </div>

        <p className="text-sm sm:text-base whitespace-pre-line leading-relaxed font-medium">
          {data.plain_text}
        </p>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 pt-1">
          {data.escalation.emergency_number && (
            <a
              href={`tel:${data.escalation.emergency_number}`}
              className="flex items-center justify-center gap-2 rounded-xl bg-red-600 px-3 py-2.5 text-sm font-bold text-white hover:bg-red-700 transition"
            >
              <Phone className="h-4 w-4" />
              Call {data.escalation.emergency_number} (Emergency)
            </a>
          )}
          {data.escalation.poison_helpline && (
            <a
              href={`tel:${data.escalation.poison_helpline.replace(/[^0-9+]/g, "")}`}
              className="flex items-center justify-center gap-2 rounded-xl bg-red-700 px-3 py-2.5 text-sm font-bold text-white hover:bg-red-800 transition"
            >
              <Phone className="h-4 w-4" />
              Poison Helpline: {data.escalation.poison_helpline}
            </a>
          )}
          <a
            href={`tel:${data.escalation.kisan_call_centre.replace(/[^0-9+]/g, "")}`}
            className="flex items-center justify-center gap-2 rounded-xl border border-red-400 bg-white px-3 py-2.5 text-sm font-semibold text-red-900 hover:bg-red-100 transition"
          >
            <Phone className="h-4 w-4" />
            Kisan Call Centre
          </a>
        </div>
      </div>
    );
  }

  // No-source / Off-topic / Refused / Fallback plain text cards
  if (
    data.status === "no_source" ||
    data.status === "off_topic" ||
    data.status === "refused" ||
    data.status === "fallback_text"
  ) {
    const isRefused = data.status === "refused";
    return (
      <div
        className={`rounded-2xl border p-4 sm:p-5 shadow-sm space-y-3 ${
          isRefused
            ? "border-amber-400 bg-amber-50 text-amber-950"
            : "border-emerald-200 bg-white text-slate-800"
        }`}
      >
        <div className="flex items-center gap-2 font-semibold text-sm sm:text-base">
          <ShieldAlert className="h-5 w-5 text-amber-700 shrink-0" />
          <span>
            {data.status === "no_source"
              ? "No Official Source Match Found"
              : data.status === "off_topic"
              ? "Agriculture Advisory Scope"
              : data.status === "refused"
              ? "Safety Guardrail Notice"
              : "Advisory Note"}
          </span>
        </div>

        <p className="text-sm leading-relaxed whitespace-pre-line">
          {data.plain_text}
        </p>

        {/* Sources if fallback_text */}
        {data.sources && data.sources.length > 0 && (
          <div className="pt-2 border-t border-slate-100 space-y-1.5">
            <p className="text-xs font-semibold text-slate-600 uppercase tracking-wide">
              Sources Checked
            </p>
            <div className="flex flex-wrap gap-1.5">
              {data.sources.map((src, i) => (
                <a
                  key={`${src.url}-${i}`}
                  href={src.url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 rounded-lg bg-emerald-50 border border-emerald-200 px-2.5 py-1 text-xs text-emerald-900 hover:bg-emerald-100"
                >
                  <span>
                    {src.title} ({src.date || "n.d."})
                  </span>
                  <ExternalLink className="h-3 w-3" />
                </a>
              ))}
            </div>
          </div>
        )}

        {/* Red safety notice + escalation */}
        <div className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs font-medium text-red-800">
          {data.safety_notice}
        </div>
        <EscalationFooter escalation={data.escalation} />
      </div>
    );
  }

  // Full Structured Advisory Card
  const tabItems: { key: AdviceTab; label: string; icon: React.ReactNode; items: string[] }[] = [
    {
      key: "cultural",
      label: `Cultural (${data.advice.cultural?.length || 0})`,
      icon: <Sprout className="h-3.5 w-3.5" />,
      items: data.advice.cultural || [],
    },
    {
      key: "biological",
      label: `Biological (${data.advice.biological?.length || 0})`,
      icon: <Leaf className="h-3.5 w-3.5" />,
      items: data.advice.biological || [],
    },
    {
      key: "chemical",
      label: `Chemical (${data.advice.chemical?.length || 0})`,
      icon: <FlaskConical className="h-3.5 w-3.5" />,
      items: data.advice.chemical || [],
    },
  ];

  const currentAdvice = tabItems.find((t) => t.key === activeTab)?.items || [];

  return (
    <div className="rounded-2xl border border-emerald-200 bg-white p-4 sm:p-5 shadow-sm space-y-4 text-slate-900">
      {/* Top Source / Date Stamp */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-emerald-100 pb-2.5">
        <div className="flex items-center gap-2 text-emerald-900 font-bold text-sm sm:text-base">
          <BookOpen className="h-4 w-4 text-emerald-700" />
          <span>Crop Disease Advisory</span>
        </div>
        {data.sources.length > 0 && (
          <span className="text-[11px] font-medium text-emerald-800 bg-emerald-50 border border-emerald-200 rounded-full px-2.5 py-0.5">
            {data.sources[0].publisher.split(",")[0]} • {data.sources[0].date || "n.d."}
          </span>
        )}
      </div>

      {/* Likely Issues with Confidence Badge */}
      {data.likely_issues.length > 0 && (
        <div className="space-y-2">
          <h4 className="text-xs font-bold uppercase tracking-wider text-emerald-800">
            Likely Issues
          </h4>
          <div className="space-y-2">
            {data.likely_issues.map((issue, idx) => (
              <div
                key={`${issue.name}-${idx}`}
                className="rounded-xl border border-slate-200 bg-slate-50/70 p-3 space-y-1"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold text-sm text-slate-900">
                    {issue.name}
                  </span>
                  <span
                    className={`text-[11px] font-semibold uppercase px-2 py-0.5 rounded-full border ${
                      CONFIDENCE_STYLES[issue.confidence] || CONFIDENCE_STYLES.low
                    }`}
                  >
                    {issue.confidence} confidence
                  </span>
                </div>
                <p className="text-xs sm:text-sm text-slate-700 leading-relaxed">
                  {issue.why}
                </p>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Cultural / Biological / Chemical Management Tabs */}
      <div className="space-y-2.5">
        <h4 className="text-xs font-bold uppercase tracking-wider text-emerald-800">
          Recommended Management
        </h4>
        <div className="flex flex-wrap gap-1.5 border-b border-slate-200 pb-2">
          {tabItems.map((tab) => {
            const isActive = activeTab === tab.key;
            return (
              <button
                key={tab.key}
                type="button"
                onClick={() => setActiveTab(tab.key)}
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition cursor-pointer ${
                  isActive
                    ? "bg-emerald-700 text-white shadow-xs"
                    : "bg-emerald-50 text-emerald-900 hover:bg-emerald-100"
                }`}
              >
                {tab.icon}
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>

        <div className="rounded-xl bg-emerald-50/40 border border-emerald-100 p-3">
          {currentAdvice.length > 0 ? (
            <ul className="list-disc pl-4 space-y-1.5 text-xs sm:text-sm text-slate-800">
              {currentAdvice.map((step, idx) => (
                <li key={idx} className="leading-relaxed">
                  {step}
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-xs sm:text-sm text-slate-500 italic">
              No specific {activeTab} measures listed in the retrieved official guidance.
            </p>
          )}
        </div>
      </div>

      {/* Weather & Spray-Window Card */}
      {(data.weather_note || data.spray_window || data.disease_risk) && (
        <div className="rounded-xl border border-sky-200 bg-sky-50/60 p-3.5 space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-sky-900">
              <CloudRain className="h-4 w-4 text-sky-700" />
              <span>Live Weather & Spray Window</span>
            </div>
            {data.disease_risk?.risk_level && (
              <span className="text-[11px] font-semibold rounded-full bg-sky-100 border border-sky-300 px-2.5 py-0.5 text-sky-900">
                Weather risk: {data.disease_risk.risk_level.toUpperCase()} (not a diagnosis)
              </span>
            )}
          </div>

          {data.weather_note && (
            <p className="text-xs sm:text-sm text-slate-800 leading-relaxed">
              {data.weather_note}
            </p>
          )}

          {data.spray_window && data.spray_window.available && (
            <div className="text-xs text-sky-950 bg-white/80 rounded-lg border border-sky-200 p-2.5 space-y-1">
              <div className="font-semibold">
                Spray Window (Next 48h):{" "}
                {data.spray_window.spray_recommended ? (
                  <span className="text-emerald-700">Suitable slots available</span>
                ) : (
                  <span className="text-amber-700">Avoid spraying</span>
                )}
              </div>
              {data.spray_window.best_slots && data.spray_window.best_slots.length > 0 && (
                <div className="flex flex-wrap gap-1.5 pt-0.5">
                  {data.spray_window.best_slots.map((slot, i) => (
                    <span
                      key={i}
                      className="rounded-md bg-emerald-50 border border-emerald-200 px-2 py-0.5 text-[11px] font-medium text-emerald-900"
                    >
                      {slot}
                    </span>
                  ))}
                </div>
              )}
              {data.spray_window.reason && (
                <p className="text-slate-600">{data.spray_window.reason}</p>
              )}
            </div>
          )}
        </div>
      )}

      {/* Follow-up Question */}
      {data.follow_up_question && (
        <div className="rounded-xl border border-amber-200 bg-amber-50/60 p-3 flex items-start gap-2">
          <HelpCircle className="h-4 w-4 text-amber-700 shrink-0 mt-0.5" />
          <div className="text-xs sm:text-sm text-amber-950">
            <span className="font-semibold">Follow-up check: </span>
            {data.follow_up_question}
          </div>
        </div>
      )}

      {/* Cited Sources */}
      {data.sources.length > 0 && (
        <div className="space-y-1.5">
          <h4 className="text-xs font-bold uppercase tracking-wider text-slate-600">
            Official Sources Cited
          </h4>
          <div className="grid grid-cols-1 gap-1.5">
            {data.sources.map((src, idx) => (
              <a
                key={`${src.url}-${idx}`}
                href={src.url}
                target="_blank"
                rel="noreferrer"
                className="flex items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-800 hover:bg-emerald-50 hover:border-emerald-300 transition"
              >
                <div className="min-w-0">
                  <div className="font-semibold truncate">{src.title}</div>
                  <div className="text-[11px] text-slate-500 truncate">
                    {src.publisher} • Date: {src.date || "n.d."}
                    {src.page ? ` • Page ${src.page}` : ""}
                  </div>
                </div>
                <ExternalLink className="h-3.5 w-3.5 shrink-0 text-emerald-700" />
              </a>
            ))}
          </div>
        </div>
      )}

      {/* Mandatory Red Safety Notice */}
      <div className="rounded-xl border border-red-300 bg-red-50 px-3.5 py-2.5 text-xs sm:text-sm font-semibold text-red-800 flex items-start gap-2">
        <ShieldAlert className="h-4 w-4 shrink-0 text-red-600 mt-0.5" />
        <span>{data.safety_notice}</span>
      </div>

      {/* Escalation Footer */}
      <EscalationFooter escalation={data.escalation} />
    </div>
  );
}

function EscalationFooter({ escalation }: { escalation: ChatResponsePayload["escalation"] }) {
  const telHref = `tel:${escalation.kisan_call_centre.replace(/[^0-9+]/g, "")}`;
  return (
    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 rounded-xl border border-emerald-200 bg-emerald-50/70 px-3.5 py-2.5 text-xs">
      <div className="text-emerald-950">
        <span className="font-semibold">Local KVK Guidance: </span>
        <span>{escalation.kvk_note}</span>
      </div>
      <a
        href={telHref}
        className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-emerald-700 px-3 py-1.5 font-semibold text-white hover:bg-emerald-800 transition shrink-0"
      >
        <Phone className="h-3.5 w-3.5" />
        <span>Call Kisan Call Centre ({escalation.kisan_call_centre})</span>
      </a>
    </div>
  );
}
