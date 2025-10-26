"use client";

import { useSearchParams } from "next/navigation";
import { useEffect } from "react";

export default function CallbackPage() {
  const params = useSearchParams();

  useEffect(() => {
    const code = params.get("code");
    if (!code) return;
    window.location.href = `http://localhost:8000/oauth/callback?code=${code}`;
  }, [params]);

  return <p>Signing you in…</p>;
}
