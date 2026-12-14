"""A/B probe using invented evidence cards; no real cases or diagnosis queries."""
from __future__ import annotations

import argparse
import json
import os
import time
from dataclasses import dataclass

import httpx

API = 'https://api.deepseek.com/v1/chat/completions'
SYSTEM = (
    '只按给定规则与证据作答，不补充外部事实。返回 JSON 对象，字段只包含 decision '
    '与 evidence。decision 只能是 A、B 或 ASK。evidence 是决定所需证据的卡片编号列表，'
    '排除发问本身和不相关卡片，不要解释推理过程。'
)


@dataclass(frozen=True)
class Case:
    name: str
    rule: str
    cards: dict[str, str]
    decision: str
    evidence: tuple[str, ...]


CASES = (
    Case('missing_required', '编号与封签均核对才选 A，一项未核对选 ASK。',
         {'E1': '编号核对通过', 'E2': '封签尚未检查', 'E3': '标签是蓝色'}, 'ASK', ('E1', 'E2')),
    Case('explicit_conflict', '两名独立记录人一致报绿才 A；互相冲突时 ASK。',
         {'E1': '甲报绿', 'E2': '乙报黄', 'E3': '丙只记录天气'}, 'ASK', ('E1', 'E2')),
    Case('newer_override', '只看同一对象最新的盖章记录，停用选 B，在用选 A。',
         {'E1': '甲周一在用，盖章', 'E2': '甲周二停用，盖章', 'E3': '甲周三疑似在用，未盖章'},
         'B', ('E2',)),
    Case('exception_priority', '计数达 5 可选 A；但状态为封存时必须选 B，优先引用封存卡。',
         {'E1': '计数 9', 'E2': '状态封存', 'E3': '开关是蓝色'}, 'B', ('E2',)),
    Case('scope', '只按甲车盖章的状态；开启选 A，关闭选 B。',
         {'E1': '乙车开启，盖章', 'E2': '甲车关闭，盖章', 'E3': '甲车草图画成开启'},
         'B', ('E2',)),
    Case('joint_measurement', '同一组件宽至少 2、高至少 3 才选 A；有任一未达到选 B。',
         {'E1': '该组件宽 2', 'E2': '该组件高 3', 'E3': '相邻托盘高 1'}, 'A', ('E1', 'E2')),
    Case('unknown_not_negative', '确认未安装选 B；确认已安装选 A；记录未见一律 ASK。',
         {'E1': '负责人的正式记录写着「未见安装记录」', 'E2': '现在是上午'},
         'ASK', ('E1',)),
    Case('evidence_join', '蓝柜含编号 8 的卡且卡未过期才选 A；缺卡或过期选 B。',
         {'E1': '蓝柜内有 8 号卡', 'E2': '8 号卡仍在有效期', 'E3': '红柜内 9 号卡已过期'},
         'A', ('E1', 'E2')),
)


def grade(case: Case, raw: str) -> tuple[bool, bool]:
    try:
        ans = json.loads(raw)
        if not isinstance(ans, dict) or set(ans) != {'decision', 'evidence'}:
            return False, False
        evidence = ans['evidence']
        if (not isinstance(evidence, list) or not all(isinstance(x, str) for x in evidence)
                or len(set(evidence)) != len(evidence)):
            return False, False
    except (TypeError, ValueError, RecursionError):
        return False, False
    return ans['decision'] == case.decision, set(evidence) == set(case.evidence)


def compare(client: httpx.Client, key: str, take: int) -> dict:
    results = {}
    for model, effort in [('deepseek-flash', ''), ('deepseek-v4-pro', 'high')]:
        runs = []
        for case in CASES[:take]:
            headers = {'Authorization': f'Bearer {key}'}
            body = {
                'model': model,
                'messages': [{'role': 'system', 'content': SYSTEM}, {
                    'role': 'user', 'content': json.dumps({'rule': case.rule, 'cards': case.cards},
                                                          ensure_ascii=False),
                }],
                'thinking': {'type': 'enabled' if effort else 'disabled'},
                'response_format': {'type': 'json_object'},
                'max_tokens': 1536,
            }
            if effort:
                body['reasoning_effort'] = effort
            start = time.monotonic()
            response = client.post(API, headers=headers, json=body)
            elapsed = round((time.monotonic() - start) * 1000, 2)
            # Fail once on authorization or provider failures; never print the body or retry bills.
            response.raise_for_status()
            payload = response.json()
            pick = payload['choices'][0]
            d, e = grade(case, pick['message']['content']) if pick['finish_reason'] == 'stop' else (False, False)
            usage = payload.get('usage') or {}
            runs.append({'case': case.name, 'decision': d, 'evidence': e, 'both': d and e,
                         'latency_ms': elapsed, 'total_tokens': usage.get('total_tokens')})
        results[model] = {'both': sum(x['both'] for x in runs), 'count': len(runs), 'runs': runs}
    return results


def self_check() -> None:
    for c in CASES:
        good = {'decision': c.decision, 'evidence': list(c.evidence)}
        assert grade(c, json.dumps(good)) == (True, True)
        assert grade(c, json.dumps({**good, 'evidence': ['UNSEEN']})) == (True, False)
        assert grade(c, '') == (False, False)
    print(f'校验通过：{len(CASES)} 个虚构评测题及评分器；没有调用任何线上模型。')


def main() -> int:
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('--live', action='store_true', help='实际发送虚构题，可能产生 API 费用')
    args.add_argument('--take', type=int, default=4, choices=range(1, len(CASES) + 1))
    opts = args.parse_args()
    if not opts.live:
        self_check()
        return 0
    key = os.environ.get('LLM_API_KEY', '').strip()
    if not key:
        args.error('请在执行环境中安全设置 LLM_API_KEY，不要放在命令行或提交到仓库。')
    try:
        with httpx.Client(timeout=60, follow_redirects=False) as client:
            print(json.dumps(compare(client, key, opts.take), ensure_ascii=False, indent=2))
    except httpx.HTTPStatusError as e:
        print(f'评测停止：上游 HTTP {e.response.status_code}')
        return 1
    except (httpx.RequestError, KeyError, ValueError, TypeError, IndexError):
        print('评测停止：连接失败或上游返回无效数据。')
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
