# REFERENCE SOURCE

> 本文件保存本项目参考过的开源实现，便于后续维护时溯源。
> 完整代码请看上游仓库；以下摘录遵循原许可证，仅用于技术比对，不参与编译。

| 项目 | 仓库 | 提交 | 许可证 |
|---|---|---|---|
| DeepSeek Harness | https://github.com/deepseek-ai/deepseek-harness | `841f76d` | MIT |
| ZCode | https://github.com/zai-org/ZCode | `a4b4445` | Apache-2.0 |

---

## 1. DeepSeek Harness

### 1.1 SSE 帧解析

`packages/llm/llm-deepseek/src/sse.ts`（全文，28 行）。

要点：交给 `eventsource-parser`；心跳注释触发 `activity()` 喂看门狗；坏 JSON 直接抛
`MALFORMED_RESPONSE`，不静默跳过。

```ts

/** SSE framing delegated to eventsource-parser; JSON errors remain provider failures. */

import { EventSourceParserStream } from 'eventsource-parser/stream'
import { LlmError } from '@deepseek-ai/dsh-llm'
import { object } from './replay.ts'
import { providerError } from './transport.ts'

/** Decode complete SSE frames without treating an unterminated tail as an event.
 * @param body - provider response bytes.
 * @param activity - pulse the idle watchdog for events and heartbeat comments.
 * @returns JSON events, including message_stop; the translator owns completion.
 */
export async function* parseSse(body: ReadableStream<BufferSource>, activity: () => void): AsyncGenerator<Record<string, unknown>> {
  const events = body.pipeThrough(new TextDecoderStream()).pipeThrough(new EventSourceParserStream({ onComment: activity }))
  for await (const frame of events) {
    activity()
    let raw: unknown
    try { raw = JSON.parse(frame.data) } catch (_invalidSseJson) {
      throw new LlmError('DeepSeek Messages SSE contains invalid JSON', 'MALFORMED_RESPONSE')
    }
    const event = object(raw)
    if (typeof event.type !== 'string' || (frame.event !== undefined && frame.event !== event.type)) {
      throw new LlmError('DeepSeek Messages SSE event type mismatch', 'MALFORMED_RESPONSE')
    }
    if (event.type === 'error') throw providerError(event, undefined)
    yield event
  }
}
```

### 1.2 delta 翻译

`packages/llm/llm-deepseek/src/translate.ts`（节选 `deltaChunk`）。

要点：text / reasoning / tool-call 三类增量分开产出，互不混淆；未知 delta 视为协议错误。

```ts

function deltaChunk(block: Block, raw: unknown): StreamChunk | undefined {
  const delta = object(raw)
  const content = block.content
  if (delta.type === 'text_delta' && content.type === 'text') {
    const text = string(delta.text)
    content.text += text
    return { type: 'text-delta', index: block.index, text }
  }
  if (delta.type === 'thinking_delta' && content.type === 'reasoning') {
    const text = string(delta.thinking)
    content.text += text
    return { type: 'reasoning-delta', index: block.index, text }
  }
  if (delta.type === 'signature_delta' && content.type === 'reasoning') {
    block.replay.signature = (block.replay.signature ?? '') + string(delta.signature)
    return undefined
  }
  if (delta.type === 'input_json_delta' && content.type === 'tool-call') {
    const argumentsDelta = string(delta.partial_json)
    block.json += argumentsDelta
    return { type: 'tool-call-delta', index: block.index, id: content.id, argumentsDelta }
  }
  return malformed(`unsupported delta ${String(delta.type)} for ${content.type}`)
}

```

### 1.3 空闲看门狗

`packages/llm/llm-deepseek/src/adapter.ts`（节选 `generate`）。

要点：`idleWatchdog` 看的是“多久没来事件”，不是总耗时；取消用 `AbortSignal.any` 合并调用方与内部信号。

```ts

  private async * generate(options: GenerateOptions<string>, connection: C): AsyncGenerator<StreamChunk> {
    const consumer = new AbortController()
    const signal = options.signal === undefined ? consumer.signal : AbortSignal.any([consumer.signal, options.signal])
    using watchdog = idleWatchdog(signal, connection.streamIdleTimeoutMs, 'MESSAGES_IDLE')
    const iterator = this.request(options, connection, watchdog.signal, () => { watchdog.pulse() })
    try {
      while (true) {
        const next = await watchdog.next(iterator)
        if (next.done) return
        yield next.value
      }
    } catch (error) {
      if (timeoutOf(watchdog.signal, 'MESSAGES_IDLE') !== undefined) throw new LlmError('DeepSeek Messages stream idle timeout', 'TIMEOUT', { cause: error })
      if (options.signal?.aborted) throw new LlmError('DeepSeek Messages request aborted', 'ABORTED', { cause: error })
      if (error instanceof LlmError) throw error
      throw new LlmError('DeepSeek Messages transport failed', 'TRANSPORT', { cause: error })
    } finally {
      consumer.abort()
      // The abort above owns the socket teardown. A demand the deadline abandoned
```

---

## 2. ZCode

### 2.1 重试边界

`apps/zcode-cli/packages/adapters/src/model/stream-retry-boundary.ts`（全文，24 行）。

要点：只把 `start / *_start / tool_input_*` 和**空** delta 视为可重试前奏；
首个非空 `text_delta` 或 `reasoning_delta` 一旦出现，就不允许整段重试，否则用户会看到重复文本。

```ts

import type { ModelStreamEvent } from "@zcode/contracts";

// Note: these events are buffered, not yielded, until a committed stream boundary appears.
// If a network reset happens first, the partial tool-input attempt can be discarded.
// 非空 reasoning_delta 是用户感知的首个输出 token，不能等待正文或工具边界才释放。
const RETRY_SAFE_PRELUDE_STREAM_EVENT_TYPES = new Set<ModelStreamEvent["type"]>([
  "start",
  "text_start",
  "text_end",
  "reasoning_start",
  "reasoning_end",
  "tool_input_start",
  "tool_input_delta",
  "tool_input_end",
]);

export function isRetrySafePreludeStreamEvent(event: ModelStreamEvent): boolean {
  // SDK 把纯签名转成空 reasoning_delta；将其视为已输出会停止 adapter retry，
  // 而 core 无文本、无完整工具调用时也无法恢复。空 delta 随前奏暂存，成功时保留签名原序释放。
  if (event.type === "reasoning_delta" || event.type === "text_delta") {
    return event.text.length === 0;
  }
  return RETRY_SAFE_PRELUDE_STREAM_EVENT_TYPES.has(event.type);
}
```

### 2.2 空闲超时

`apps/zcode-cli/packages/adapters/src/model/stream-idle-timeout.ts`（节选）。

要点：基础空闲超时按重试次数递增（每次 +30s），并给出可识别的错误码，便于上层决定是否重试。

```ts

import { DEFAULT_MODEL_STREAM_IDLE_TIMEOUT_MS } from "@zcode/contracts";

export { DEFAULT_MODEL_STREAM_IDLE_TIMEOUT_MS } from "@zcode/contracts";

export const MODEL_STREAM_IDLE_TIMEOUT_RETRY_INCREMENT_MS = 30_000;

export function resolveModelStreamIdleTimeoutMs(options: {
  baseTimeoutMs?: number;
  retryNumber?: number;
}): number {
  const baseTimeoutMs =
    options.baseTimeoutMs === undefined || !Number.isFinite(options.baseTimeoutMs)
      ? DEFAULT_MODEL_STREAM_IDLE_TIMEOUT_MS
      : options.baseTimeoutMs;
  if (baseTimeoutMs <= 0) {
    return baseTimeoutMs;
  }

  const retryNumber =
    options.retryNumber === undefined || !Number.isFinite(options.retryNumber)
      ? 0
      : Math.max(0, Math.floor(options.retryNumber));
  return baseTimeoutMs + retryNumber * MODEL_STREAM_IDLE_TIMEOUT_RETRY_INCREMENT_MS;
}

class ModelStreamIdleTimeoutError extends Error {
  readonly code = "MODEL_STREAM_IDLE_TIMEOUT";
  readonly idleMs: number;
  readonly timeoutMs: number;

  constructor(options: { idleMs: number; timeoutMs: number }) {
    super(`Model stream stalled: no event received for ${options.timeoutMs}ms.`);
    this.name = "ModelStreamIdleTimeoutError";
    this.idleMs = options.idleMs;
    this.timeoutMs = options.timeoutMs;
  }
}

export function isModelStreamIdleTimeoutError(
  error: unknown,
): error is ModelStreamIdleTimeoutError {
  if (error instanceof ModelStreamIdleTimeoutError) {
    return true;
  }

```

---

## 3. 本项目的对应实现

| 参考模式 | 本项目落点 | 差异 |
|---|---|---|
| SSE 帧解析 + 心跳看门狗 | `backend/app/llm/client.py` 的 `_stream_once` | 用 httpx `aiter_lines`，读超时兼作空闲超时；心跳行直接忽略 |
| 坏帧处理 | 同上 | 记录后跳过，最终 JSON 解析失败则整体回退模板 |
| 多类增量 | `backend/app/llm/stream_json.py` | 输出是单个 JSON，只提取 `answer` 字段；sections 在结束时一次性解析 |
| 首字前重试 | `backend/app/llm/client.py` 的 `stream_polish` | 只在“未吐出任何字符”时重试一次 |
| 空闲超时 | `.env` 的 `LLM_TIMEOUT`（默认 15s） | 暂未做按重试递增 |
| 流中断收尾 | `backend/app/api/predict.py` + `web/src/lib/sse.ts` | 服务端补 `done`，前端未收到 `done` 时主动结束气泡 |
| 推理行内披露 | `web/src/features/diagnosis/components/InlineThinking.vue` | 参照 harness `ReasoningRow`：渲染在 assistant 气泡内，收起态一行摘要（运行中显示当前步骤），展开后是步骤时间线 + 推理原文 |
| 流式摘要 | 同上 `metaText` | 运行中 `N 步 · 当前动作…`，结束后 `N 步 · 总耗时` |

---

## 4. 维护约定

- 新增参考实现：摘录不超过 80 行，必须注明仓库、提交号、文件路径、许可证。
- 只摘录与当前设计相关的片段，不整仓拷贝，避免体积与许可证扩散。
- 文件名遵循 `docs/` 命名规范（见 `ENGINEERING_STANDARDS.md` 第 12 节）。
