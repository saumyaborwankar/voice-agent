"use client";

import { Thread } from "@/components/thread";
import { StreamProvider } from "@/providers/Stream";
import { ThreadProvider } from "@/providers/Thread";
import { ArtifactProvider } from "@/components/thread/artifact";
import { Toaster } from "@/components/ui/sonner";
import React, { useEffect, useState } from "react";
import { Login } from "@/components/login";
import { useSearchParams } from "next/navigation";

export default function DemoPage(): React.ReactNode {
  const [loggedIn, setLoggedIn] = useState<boolean>(false);
  const params = useSearchParams();
  useEffect(() => {
    const user_id = params.get("user_id");
    if (user_id) {
      // Store user_id in local storage
      localStorage.setItem("user_id", user_id);
      setLoggedIn(true);
      return;
    }
    // Check for user_id in local storage
    const userId = localStorage.getItem("user_id");
    if (userId) {
      setLoggedIn(true);
    }
  }, []);
  return loggedIn ? (
    <React.Suspense fallback={<div>Loading (layout)...</div>}>
      <Toaster />
      <ThreadProvider>
        <StreamProvider>
          <ArtifactProvider>
            <Thread />
          </ArtifactProvider>
        </StreamProvider>
      </ThreadProvider>
    </React.Suspense>
  ) : (
    <Login />
  );
}
