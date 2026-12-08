"use client";

import { useEffect, useRef, useState } from "react";
import { AlertTriangle, Languages, MapPin, Moon, Phone, Plus, Send, Sprout, Sun, Mic, Leaf, Menu, Info, Search, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { Skeleton } from "@/components/ui/skeleton";
import { Toaster } from "sonner";
import { toast } from "sonner";
import AdvisoryCard from "@/components/AdvisoryCard";
import { ChatResponsePayload, ChatTurn, CropOption } from "@/types/chat";

const DEFAULT_CROPS: CropOption[] = [
  { id: "ragi", label: "Ragi" }, { id: "rice", label: "Rice" }, { id: "maize", label: "Maize" },
  { id: "jowar", label: "Jowar" }, { id: "tomato", label: "Tomato" }, { id: "chilli", label: "Chilli" },
  { id: "arecanut", label: "Arecanut" }, { id: "coconut", label: "Coconut" }, { id: "banana", label: "Banana" },
  { id: "grapes", label: "Grapes" }, { id: "pomegranate", label: "Pomegranate" }, { id: "mango", label: "Mango" },
  { id: "potato", label: "Potato" }, { id: "onion", label: "Onion" }, { id: "cotton", label: "Cotton" },
  { id: "groundnut", label: "Groundnut" }, { id: "tur", label: "Tur" }, { id: "sugarcane", label: "Sugarcane" },
];
const DEFAULT_DISTRICTS = ["Bagalkot","Ballari","Belagavi","Bengaluru Rural","Bengaluru Urban","Bidar","Chamarajanagar","Chikkaballapur","Chikkamagaluru","Chitradurga","Dakshina Kannada","Davanagere","Dharwad","Gadag","Hassan","Haveri","Kalaburagi","Kodagu","Kolar","Koppal","Mandya","Mysuru","Raichur","Ramanagara","Shivamogga","Tumakuru","Udupi","Uttara Kannada","Vijayanagara","Vijayapura","Yadgir"];
const STAGES = ["Sowing", "Vegetative", "Flowering", "Fruiting", "Harvest"];
const PROMPTS = ["Yellow spots on tomato leaves", "Ragi leaf blast", "Arecanut nut fall", "Paddy brown spots"];

function apiUrl(path: string) {
  if (typeof window !== "undefined" && window.location.hostname === "localhost") return `http://localhost:8000${path}`;
  return path;
}

export default function HomePage() {
  const [districts, setDistricts] = useState(DEFAULT_DISTRICTS);
  const [crops, setCrops] = useState(DEFAULT_CROPS);
  const [district, setDistrict] = useState("Bengaluru Urban");
  const [crop, setCrop] = useState("ragi");
  const [stage, setStage] = useState("Vegetative");
  const [language, setLanguage] = useState<"en" | "kn">("en");
  const [dark, setDark] = useState(false);
  const [messages, setMessages] = useState<ChatTurn[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [step, setStep] = useState("Checking safety");
  const [backendUp, setBackendUp] = useState(false);
  const [voiceSupported, setVoiceSupported] = useState(false);
  const [sources, setSources] = useState<any[]>([]);
  const [cropSearch, setCropSearch] = useState("");
  const [weather, setWeather] = useState<any>(null);
  const [weatherLoading, setWeatherLoading] = useState(false);
  const [weatherError, setWeatherError] = useState("");
  const [suggestedCrop, setSuggestedCrop] = useState<string | null>(null);
  const [lastSent, setLastSent] = useState<string>("");
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    try {
      const saved = JSON.parse(localStorage.getItem("krishimitra-state") || "{}");
      if (saved.district) setDistrict(saved.district);
      if (saved.crop) setCrop(saved.crop);
      if (saved.stage) setStage(saved.stage);
      if (saved.language) setLanguage(saved.language);
      if (saved.messages) setMessages(saved.messages);
      if (saved.dark !== undefined) setDark(saved.dark);
      else setDark(window.matchMedia("(prefers-color-scheme: dark)").matches);
    } catch {}
  }, []);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    try { localStorage.setItem("krishimitra-state", JSON.stringify({ district, crop, stage, language, dark, messages })); } catch {}
  }, [district, crop, stage, language, dark, messages]);

  useEffect(() => {
    fetch(apiUrl("/api/meta")).then(r => r.ok ? r.json() : null).then(meta => {
      if (meta?.districts) setDistricts(meta.districts);
      if (meta?.crops) setCrops(meta.crops);
    }).catch(() => {});
    fetch(apiUrl("/health")).then(r => setBackendUp(r.ok)).catch(() => setBackendUp(false));
    fetch(apiUrl("/api/sources")).then(r => r.ok ? r.json() : null).then(data => setSources(data?.sources || [])).catch(() => {});
    setVoiceSupported(typeof window !== "undefined" && ("SpeechRecognition" in window || "webkitSpeechRecognition" in window));
  }, []);

  useEffect(() => { bottomRef.current?.scrollIntoView({ behavior: "smooth" }); }, [messages, loading, step]);

  useEffect(() => {
    let active = true;
    setWeatherLoading(true);
    setWeatherError("");
    fetch(apiUrl(`/api/weather/${encodeURIComponent(district)}?crop=${encodeURIComponent(crop)}`))
      .then(r => r.ok ? r.json() : Promise.reject(new Error("Weather unavailable")))
      .then(data => { if (active) setWeather(data); })
      .catch(() => { if (active) setWeatherError("Live weather unavailable"); })
      .finally(() => { if (active) setWeatherLoading(false); });
    return () => { active = false; };
  }, [district, crop]);

  function startVoice() {
    const SpeechRecognition = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SpeechRecognition) return;
    const recognition = new SpeechRecognition();
    recognition.lang = language === "kn" ? "kn-IN" : "en-IN";
    recognition.interimResults = false;
    recognition.onresult = (event: any) => setInput(event.results[0][0].transcript);
    recognition.onerror = () => toast.error(language === "kn" ? "ಧ್ವನಿ ಗುರುತಿಸಲು ಸಾಧ್ಯವಾಗಲಿಲ್ಲ" : "Voice recognition unavailable");
    recognition.start();
  }

  async function sendMessage(text = input) {
    const message = text.trim();
    if (!message || loading) return;
    setInput("");
    setLastSent(message);
    const lower = message.toLowerCase();
    const match = crops.find(c => lower.includes(c.label.toLowerCase()) || lower.includes(c.id));
    setSuggestedCrop(match && match.id !== crop ? match.id : null);
    const stamp = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    setMessages(prev => [...prev, { id: `${Date.now()}-u`, role: "user", content: message, timestamp: stamp }]);
    setLoading(true); setStep(language === "kn" ? "ಭದ್ರತೆ ಪರಿಶೀಲನೆ" : "Checking safety");

    try {
      const history = messages.slice(-6).map(m => ({ role: m.role, content: m.content }));
      const response = await fetch(apiUrl("/api/chat/stream"), {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message, district, crop, growth_stage: stage, language, history }),
      });
      if (response.status === 429) { toast.error("Rate limit reached. Please wait and retry."); throw new Error("Rate limit reached"); }
      if (!response.ok) throw new Error(`Server returned ${response.status}`);
      const reader = response.body?.getReader();
      const decoder = new TextDecoder(); let buffer = "";
      while (reader) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const blocks = buffer.split("\n\n"); buffer = blocks.pop() || "";
        for (const block of blocks) {
          if (!block.startsWith("event:")) continue;
          const event = block.match(/^event:\s*(.+)$/m)?.[1];
          const dataLine = block.match(/^data:\s*(.+)$/m)?.[1];
          if (!event || !dataLine) continue;
          const data = JSON.parse(dataLine);
          if (event === "status") setStep(data.step);
          if (event === "answer") {
            const payload = data as ChatResponsePayload;
            setMessages(prev => [...prev, { id: `${Date.now()}-a`, role: "assistant", content: payload.plain_text || payload.likely_issues?.map(i => i.name).join(", ") || "Advisory ready", timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }), payload }]);
          }
          if (event === "error") throw new Error(data.detail || "Unable to generate advice");
        }
      }
    } catch (error) {
      if (!(error instanceof Error) || error.message === "Rate limit reached") {
        toast.error("Rate limit reached. Please wait and retry.");
        setMessages(prev => [...prev, { id: `${Date.now()}-e`, role: "assistant", content: "The advisor is temporarily busy. Please retry.", timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }), isError: true }]);
      } else {
        try {
          const fallback = await fetch(apiUrl("/api/chat"), {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ message, district, crop, growth_stage: stage, language, history: messages.slice(-6).map(m => ({ role: m.role, content: m.content })) }),
          });
          if (!fallback.ok) throw new Error("Advisor unavailable");
          const payload = await fallback.json() as ChatResponsePayload;
          setMessages(prev => [...prev, { id: `${Date.now()}-a`, role: "assistant", content: payload.plain_text || payload.likely_issues?.map(i => i.name).join(", ") || "Advisory ready", timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }), payload }]);
        } catch {
          toast.error("Unable to reach the advisor. Please retry.");
          setMessages(prev => [...prev, { id: `${Date.now()}-e`, role: "assistant", content: "Unable to reach the advisor. Please retry.", timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }), isError: true }]);
        }
      }
    } finally { setLoading(false); }
  }

  const fieldControls = (
    <div className="space-y-5">
      <div>
        <label className="mb-2 flex items-center gap-2 text-sm font-semibold"><MapPin className="size-4" />{language === "kn" ? "ಜಿಲ್ಲೆ" : "District"}</label>
        <select value={district} onChange={e => setDistrict(e.target.value)} className="h-10 w-full rounded-md border bg-background px-3 text-sm"><option value="" disabled />{districts.map(d => <option key={d}>{d}</option>)}</select>
      </div>
      <div>
        <label className="mb-2 flex items-center gap-2 text-sm font-semibold"><Sprout className="size-4" />{language === "kn" ? "ಬೆಳೆ" : "Crop"}</label>
        <div className="relative mb-2"><Search className="absolute left-2.5 top-2.5 size-3.5 text-muted-foreground" /><input value={cropSearch} onChange={e => setCropSearch(e.target.value)} placeholder="Search crops" className="h-9 w-full rounded-md border bg-background pl-8 pr-2 text-xs" /></div>
        <div className="flex max-h-52 flex-wrap gap-2 overflow-y-auto">
          {crops.filter(c => c.label.toLowerCase().includes(cropSearch.toLowerCase()) || c.id.includes(cropSearch.toLowerCase())).map(c => <button key={c.id} type="button" onClick={() => setCrop(c.id)} className={`min-w-16 rounded-md border px-2 py-2 text-xs transition ${crop === c.id ? "border-green-700 bg-green-50 text-green-900 dark:bg-green-950 dark:text-green-100" : "hover:bg-muted"}`}>{c.label}</button>)}
        </div>
      </div>
      <div>
        <label className="mb-2 block text-sm font-semibold">{language === "kn" ? "ಬೆಳವಣಿಗೆ" : "Growth stage"}</label>
        <div className="flex flex-wrap gap-1">
          {STAGES.map(s => <button key={s} type="button" onClick={() => setStage(s)} className={`rounded-full px-2.5 py-1.5 text-xs ${stage === s ? "bg-green-700 text-white" : "border"}`}>{s}</button>)}
        </div>
      </div>
      <Card className="bg-muted/40"><CardContent className="p-3">{weatherLoading ? <><Skeleton className="h-3 w-24" /><Skeleton className="mt-2 h-5 w-32" /></> : weatherError ? <div className="text-xs"><p>{weatherError}</p><button type="button" onClick={() => setDistrict(d => d)} className="mt-2 inline-flex items-center gap-1 font-semibold"><RefreshCw className="size-3" />Retry</button></div> : <><p className="text-xs text-muted-foreground">{district} · Live weather</p><p className="mt-1 text-sm font-semibold">{weather?.forecast?.current?.temperature_c ?? "--"}°C · {weather?.forecast?.current?.humidity_pct ?? "--"}% humidity</p></>}</CardContent></Card>
    </div>
  );

  const groupedSources: Record<string, any[]> = sources.reduce((acc, source) => { const key = source.crops?.[0] || "Other"; (acc[key] ||= []).push(source); return acc; }, {} as Record<string, any[]>);

  return (
    <div className="min-h-screen bg-[#f7f5ed] text-slate-950 dark:bg-[#101410] dark:text-slate-100">
      <Toaster richColors />
      <header className="sticky top-0 z-40 border-b bg-[#fbfaf4]/95 backdrop-blur dark:bg-[#101410]/95">
        <div className="mx-auto flex h-16 max-w-[1440px] items-center gap-3 px-4">
          <div className="flex size-9 items-center justify-center rounded-lg bg-green-800 text-white"><Sprout className="size-5" /></div>
          <div className="min-w-0 flex-1"><h1 className="truncate text-sm font-bold sm:text-base">KrishiMitra – Crop Disease Advisor</h1><p className="text-xs text-muted-foreground">{language === "kn" ? "ಕರ್ನಾಟಕ ಕೃಷಿ ಆರೋಗ್ಯ ಸಹಾಯಕ" : "Karnataka crop health assistant"}</p></div>
          <div className="hidden items-center gap-1 text-xs sm:flex"><span className={`size-2 rounded-full ${backendUp ? "bg-green-600" : "bg-red-500"}`} />{backendUp ? "Live" : "Offline"}</div>
          <Button variant="ghost" size="icon-sm" aria-label="Toggle language" onClick={() => setLanguage(v => v === "en" ? "kn" : "en")}><Languages className="size-4" /></Button>
          <Button variant="ghost" size="icon-sm" aria-label="Toggle dark mode" onClick={() => setDark(v => !v)}>{dark ? <Sun className="size-4" /> : <Moon className="size-4" />}</Button>
          <Dialog><DialogTrigger render={<Button variant="outline" size="sm" />}><Info className="size-4" /><span className="hidden md:inline">About sources</span></DialogTrigger><DialogContent className="max-h-[80vh] overflow-y-auto sm:max-w-xl"><DialogHeader><DialogTitle>Knowledge base sources</DialogTitle></DialogHeader><div className="space-y-4">{Object.entries(groupedSources).map(([cropName, list]) => <div key={cropName}><h3 className="mb-2 text-sm font-bold capitalize">{cropName}</h3>{list.map((source, i) => <a key={i} href={source.url} target="_blank" className="block border-t py-2 text-xs"><b>{source.title}</b><span className="block text-muted-foreground">{source.publisher} · {source.date}</span></a>)}</div>)}</div></DialogContent></Dialog>
        </div>
      </header>

      <div className="mx-auto grid max-w-[1440px] lg:grid-cols-[260px_minmax(0,760px)_1fr]">
        <aside className="hidden border-r p-4 lg:block"> <div className="sticky top-20">{fieldControls}</div></aside>
        <main className="flex min-h-[calc(100vh-64px)] flex-col px-3 py-4 sm:px-5">
          {suggestedCrop && <div className="mb-3"><button type="button" onClick={() => { setCrop(suggestedCrop); setSuggestedCrop(null); }} className="rounded-full border border-green-700 px-3 py-1.5 text-xs font-semibold text-green-800">Switch crop to {crops.find(c => c.id === suggestedCrop)?.label || suggestedCrop}</button></div>}
          <div className="mb-3 flex items-center gap-2 lg:hidden"><Sheet><SheetTrigger render={<Button variant="outline" size="sm" />}><Menu className="size-4" />Field details</SheetTrigger><SheetContent side="bottom"><SheetHeader><SheetTitle>Your field</SheetTitle></SheetHeader><div className="p-4">{fieldControls}</div></SheetContent></Sheet><div className="flex gap-1 overflow-hidden"><Badge variant="secondary">{district}</Badge><Badge variant="outline">{crop}</Badge><Badge variant="outline">{stage}</Badge></div></div>
          {messages.length === 0 ? (
            <section className="flex flex-1 flex-col items-center justify-center pb-16 text-center">
              <div className="mb-4 flex size-14 items-center justify-center rounded-xl bg-green-100 text-green-800 dark:bg-green-950"><Leaf className="size-7" /></div>
              <h2 className="text-xl font-bold sm:text-2xl">{language === "kn" ? "ನಿಮ್ಮ ಬೆಳೆ ಸಮಸ್ಯೆಯನ್ನು ವಿವರಿಸಿ" : "Describe what you are seeing in your field"}</h2>
              <p className="mt-2 max-w-lg text-sm text-muted-foreground">{language === "kn" ? "ಲಕ್ಷಣಗಳನ್ನು ಸರಳವಾಗಿ ಬರೆಯಿರಿ" : "Use symptoms, crop stage, and district for a sourced advisory."}</p>
              <div className="mt-7 grid w-full max-w-2xl grid-cols-1 gap-3 sm:grid-cols-2">{PROMPTS.map(prompt => <button key={prompt} type="button" onClick={() => sendMessage(prompt)} className="rounded-lg border bg-card p-4 text-left text-sm font-medium shadow-sm transition hover:-translate-y-0.5 hover:border-green-700"><Sprout className="mr-2 inline size-4 text-green-700" />{prompt}</button>)}</div>
            </section>
          ) : (
            <div className="space-y-5 pb-4">
              {messages.map(turn => <div key={turn.id} className={`flex ${turn.role === "user" ? "justify-end" : "justify-start"}`}><div className={turn.role === "user" ? "max-w-[82%] rounded-lg bg-green-800 px-4 py-3 text-sm text-white" : "w-full max-w-[900px]"}>{turn.role === "user" ? <><p className="whitespace-pre-wrap">{turn.content}</p><time className="mt-1 block text-right text-[10px] opacity-70">{turn.timestamp}</time></> : turn.payload ? <AdvisoryCard data={turn.payload} onFollowUpClick={sendMessage} /> : <Card className={turn.isError ? "border-red-300" : ""}><CardContent className="p-4 text-sm">{turn.content}</CardContent></Card>}</div></div>)}
              {loading && <Card><CardContent className="space-y-3 p-4"><div className="text-sm font-semibold">{step}</div><div className="grid grid-cols-4 gap-2">{["Checking safety","Searching guidelines","Fetching weather","Writing advice"].map(s => <div key={s} className={`h-1.5 rounded ${step.includes(s) || step === s ? "bg-green-700" : "bg-muted"}`} />)}</div><Skeleton className="h-24 w-full" /></CardContent></Card>}
            </div>
          )}
          <div ref={bottomRef} />
          <div className="sticky bottom-0 mt-auto border-t bg-[#f7f5ed]/95 py-3 backdrop-blur dark:bg-[#101410]/95"><form onSubmit={e => { e.preventDefault(); sendMessage(); }} className="flex items-end gap-2">
            {voiceSupported && <Button type="button" variant="outline" size="icon-lg" aria-label="Voice input" onClick={startVoice}><Mic className="size-5" /></Button>}
            <Textarea value={input} onChange={e => setInput(e.target.value)} onKeyDown={e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendMessage(); } }} placeholder={language === "kn" ? "ಲಕ್ಷಣಗಳನ್ನು ವಿವರಿಸಿ…" : "Describe the symptoms…"} maxLength={1000} className="min-h-12 resize-none" />
            <Button type="submit" size="icon-lg" disabled={loading || !input.trim()} aria-label="Send"><Send className="size-5" /></Button>
          </form><div className="mt-2 flex justify-between gap-2 text-[11px] text-muted-foreground"><span className="truncate">{district} · {crop} · {stage}</span>{lastSent && <button type="button" onClick={() => sendMessage(lastSent)} className="shrink-0 inline-flex items-center gap-1"><RefreshCw className="size-3" />Retry</button>}<button type="button" onClick={() => setMessages([])} className="inline-flex items-center gap-1"><Plus className="size-3" />New chat</button></div></div>
        </main>
        <aside className="hidden border-l p-4 xl:block"><div className="sticky top-20"><Card><CardContent className="p-4"><p className="text-xs font-semibold uppercase text-muted-foreground">Field summary</p><p className="mt-2 text-sm font-bold">{district}</p><p className="text-sm">{crop} · {stage}</p></CardContent></Card></div></aside>
      </div>
    </div>
  );
}
