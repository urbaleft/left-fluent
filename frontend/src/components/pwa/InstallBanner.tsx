"use client";

import React, { useEffect, useState } from "react";
import { Download, Share, X } from "lucide-react";

interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed"; platform: string }>;
}

const DISMISS_STORAGE_KEY = "left_fluent_install_banner_dismissed_v1";

export default function InstallBanner() {
  const [deferredPrompt, setDeferredPrompt] =
    useState<BeforeInstallPromptEvent | null>(null);
  const [showIosGuide, setShowIosGuide] = useState<boolean>(false);
  const [dismissed, setDismissed] = useState<boolean>(false);

  useEffect(() => {
    if (typeof window === "undefined") {
      return;
    }

    // Register lightweight static Service Worker
    if ("serviceWorker" in navigator) {
      void navigator.serviceWorker.register("/sw.js").catch(() => {
        // Non-blocking in restricted webviews
      });
    }

    if (window.sessionStorage.getItem(DISMISS_STORAGE_KEY) === "1") {
      setDismissed(true);
      return;
    }

    const isStandalone =
      window.matchMedia("(display-mode: standalone)").matches ||
      Boolean((window.navigator as Navigator & { standalone?: boolean }).standalone);

    if (isStandalone) {
      return;
    }

    const ua = window.navigator.userAgent || "";
    const isIosDevice = /iPhone|iPad|iPod/i.test(ua);
    const isSafariEngine =
      /Safari/i.test(ua) && !/CriOS|FxiOS|EdgiOS|OPiOS/i.test(ua);

    if (isIosDevice && isSafariEngine) {
      setShowIosGuide(true);
    }

    const onBeforeInstallPrompt = (e: Event) => {
      e.preventDefault();
      setDeferredPrompt(e as BeforeInstallPromptEvent);
    };

    const onAppInstalled = () => {
      setDeferredPrompt(null);
      setShowIosGuide(false);
    };

    window.addEventListener("beforeinstallprompt", onBeforeInstallPrompt);
    window.addEventListener("appinstalled", onAppInstalled);

    return () => {
      window.removeEventListener("beforeinstallprompt", onBeforeInstallPrompt);
      window.removeEventListener("appinstalled", onAppInstalled);
    };
  }, []);

  if (dismissed || (!showIosGuide && !deferredPrompt)) {
    return null;
  }

  const handleDismiss = () => {
    setDismissed(true);
    if (typeof window !== "undefined") {
      window.sessionStorage.setItem(DISMISS_STORAGE_KEY, "1");
    }
  };

  const handleNativeInstall = async () => {
    if (!deferredPrompt) {
      return;
    }
    await deferredPrompt.prompt();
    await deferredPrompt.userChoice;
    setDeferredPrompt(null);
  };

  return (
    <div className="bg-obsidian-950/95 border-b border-obsidian-800 px-4 py-2.5 pl-safe pr-safe">
      <div className="max-w-7xl mx-auto flex items-center justify-between gap-3 text-xs">
        {showIosGuide ? (
          <div className="flex items-center gap-2.5 text-slate-200">
            <Share className="w-4 h-4 text-fluent-emerald shrink-0" />
            <span>
              Toca <strong>Compartir</strong> →{" "}
              <strong>Agregar a inicio</strong> para activar{" "}
              <strong>LEFT Fluent</strong> a pantalla completa.
            </span>
          </div>
        ) : (
          <div className="flex items-center gap-3 text-slate-200">
            <span>
              Instala <strong>LEFT Fluent</strong> como app dedicada para audio
              sin fricción y acceso instantáneo.
            </span>
            <button
              type="button"
              onClick={() => void handleNativeInstall()}
              className="shrink-0 min-h-[34px] px-3.5 rounded-xl bg-fluent-emerald text-obsidian-950 font-bold flex items-center gap-1.5 hover:brightness-110 transition"
            >
              <Download className="w-3.5 h-3.5" />
              <span>Instalar App</span>
            </button>
          </div>
        )}

        <button
          type="button"
          onClick={handleDismiss}
          aria-label="Cerrar aviso de instalación"
          className="p-1.5 rounded-lg text-slate-400 hover:text-white"
        >
          <X className="w-4 h-4" />
        </button>
      </div>
    </div>
  );
}
