---
id: ai-local-model
title: A model on this computer (Ollama or LM Studio)
shelf: ai
order: 40
screens: setup
summary: Free and private: run Ollama or LM Studio, find its models from Settings, and save one.
keywords: local model, ollama, lm studio, find models, chat address, localhost, 11434, 1234, private, free, llama
---
A model on this computer is free and private: nothing leaves your computer. Smaller models judge and write less well.

## Steps

1. Install [Ollama](https://ollama.com/download) or [LM Studio](https://lmstudio.ai/) and download a model in it. In LM Studio, start its local server.
2. In **Settings**, under **AI provider**, pick **A model on this computer**.
3. Check the **Chat address** (see the table below).
4. Press **Find models** and pick one in **Model**.
5. Press **Save the local model**.
6. Press **Check the AI connection**.

| App | Chat address |
|---|---|
| Ollama | `http://localhost:11434/v1/chat/completions` |
| LM Studio | `http://localhost:1234/v1/chat/completions` |

## If it does not work

- `Nothing answers at ...`: start Ollama or LM Studio's local server first.
- `The server runs but has no model yet.`: download a model in Ollama or LM Studio.
- An error from the server: open Ollama or LM Studio and check that a model is installed.

## Good to know

- Ollama or LM Studio must be running whenever Lite searches or writes.
- Any server that speaks the same language as OpenAI's chat address works too.
