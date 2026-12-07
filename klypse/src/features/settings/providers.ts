import { z } from "zod";

export const providers: { name: string; models: string[]; endpoint?: string }[] = [
  { name: "OpenAI", models: ["GPT-4.1 mini","GPT-4.1","GPT-4o"] },
  { name: "Gemini", models: ["Gemini 2.5 Flash","Gemini 2.5 Pro"] },
  { name: "Grok", models: ["Grok 3 mini","Grok 3"] },
  { name: "Groq", models: ["Llama 3.3 70B Versatile","Llama 3.1 8B Instant"] },
  { name: "Anthropic", models: ["Claude Sonnet 4","Claude Opus 4"] },
  { name: "OpenRouter", models: ["OpenRouter Auto"], endpoint: "https://openrouter.ai/api/v1" },
  { name: "DeepSeek", models: ["DeepSeek Chat","DeepSeek Reasoner"] },
  { name: "Mistral", models: ["Mistral Small","Mistral Medium"] },
  { name: "Ollama", models: ["llama3.2","qwen3"], endpoint: "http://localhost:11434/v1" },
  { name: "LM Studio", models: ["Local model"], endpoint: "http://localhost:1234/v1" },
  { name: "Custom OpenAI-compatible", models: [""], endpoint: "" },
];

export const providerSchema = z.object({
  provider: z.string().refine((name) => providers.some((item) => item.name === name), "Choose a provider."),
  model: z.string().trim().min(1, "Enter a model.").max(100),
  baseUrl: z.string().trim().max(250),
}).superRefine(({ provider, baseUrl }, context) => {
  if (providers.find((item) => item.name === provider)?.endpoint === undefined) return;
  if (!z.url({ protocol: /^https?$/ }).safeParse(baseUrl).success) {
    context.addIssue({ code: "custom", path: ["baseUrl"], message: "Enter a valid HTTP or HTTPS base URL." });
    return;
  }
  const endpoint = new URL(baseUrl);
  if (endpoint.username || endpoint.password || endpoint.search || endpoint.hash) {
    context.addIssue({ code: "custom", path: ["baseUrl"], message: "Use a base URL without credentials, query parameters, or fragments." });
  }
});
