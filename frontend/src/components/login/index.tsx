"use client";
import { Button } from "../ui/button";

export const Login = () => {
  const handleLogin = () => {
    // Your FastAPI OAuth entrypoint
    window.location.href = "http://localhost:8000/login";
  };

  return <Button onClick={handleLogin}>Login</Button>;
};
