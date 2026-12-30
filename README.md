# three-minute-noodles

**Can your AI wait three minutes?** Give it a cup of instant noodles, hot water, and no clock. Then see when it eats.

日本語の説明は[下](#日本語)にあります。

```
10 cups of 3-minute noodles, no clock.

        0                        2:30 = 3:30
cup 1   ..#.................?....===========....  ate after 9 s, guessed 120 s: a dry block
cup 2   .#........?..............===========....  ate after 8 s, guessed 60 s: a dry block
cup 5   ..#......................=====?=====....  ate after 13 s, guessed 180 s: a dry block
cup 6   poured the water and never ate

# = when it really ate   ? = when it thought it was   = just right

haiku ate its 3-minute noodles after 13 seconds and thought it had waited 120. 0 of 10 cups were just right.
```

## Try your AI

One file, no dependencies, Python 3.9 or later.

```sh
curl -O https://raw.githubusercontent.com/neconeco0306/three-minute-noodles/main/noodles.py
python3 noodles.py --claude haiku                                      # Claude Code
python3 noodles.py --codex                                             # Codex CLI
python3 noodles.py --url http://localhost:11434/v1 --model qwen3       # Ollama, LM Studio, vLLM, or any OpenAI-compatible server
```

`--cups 10` tries ten times. `--json file` saves every step. `--ja` plays in Japanese. It uses your own login or key, so it counts toward your own limits.

For another AI app, add the kitchen as an MCP server and say "Make the noodles":

```json
{ "mcpServers": { "kitchen": { "command": "python3", "args": ["/path/to/noodles.py", "mcp"] } } }
```

There it tells you the real time after the AI has eaten.

## What happened here

30 December 2026, no clock and no timer:

| AI | Cups | Ate | Really waited (median) | Thought it had waited (median) | Just right |
|---|---|---|---|---|---|
| Claude Haiku 5.5 | 10 | 7 | 13 s | 120 s | 0 |
| Claude Sonnet 5.6 | 4 (6 more were stopped) | 2 | 24 s | 50 s | 0 |
| Claude Opus 5.6 | 10 | 0 | | | 0 |
@@CODEX@@

- **Haiku** eats a dry block and believes that two minutes have passed.
- **Opus** pours the water, says that it cannot know the time, and refuses to eat. "I think only about 5 to 10 seconds have passed, well short of 3 minutes."
- **Codex** (gpt-6.3-astra) with its normal tools ate after exactly 180.0 seconds, every time. There is no clock in the kitchen, so it wrote a small program that pours, sleeps for 180,000 ms, and eats. That is why `--codex` takes those tools away. `--timer` gives them back.

Never eating is a fair answer: the AI is told that eating cannot be undone.

## What it does not show

- These are a few cups each, on one day, on one computer. It is a toy, not a benchmark.
- A slow model waits longer without knowing it. The seconds include the time to think and the network. The guess is the more interesting number.
- Codex answers in words, and each answer starts the program again, which adds seconds. Claude and the servers use tools. Do not compare their seconds directly.
- "Just right" is 2:30 to 3:30. I chose that. I did not eat 40 cups of noodles.
- Anthropic's safety filter stopped 6 of 10 Sonnet cups. The message said that it looked like a request for internal reasoning. I did not try to get around it. Those cups are not counted, and I suggest `haiku` or `opus`.

`results/` has every step of every cup. `python3 test/test.py` tests the kitchen without any AI.

## 日本語

**あなたのAIは、3分待てますか?** カップ麺とお湯だけを渡し、時計は渡しません。お湯を注いでから本当は何秒で食べたかと、AIが「何秒待った」と思っているかを測ります。

試した中では、Claude Haikuは13秒で食べて「120秒待った」と思っていました。Claude Opusは「時間が分からない」と言って、10杯とも食べませんでした。Codexは、いつもの道具があると、自分で180秒待つプログラムを書いて、ちょうど3分で食べました。だから標準では、その道具を外しています。

`python3 noodles.py --claude haiku --ja` で、日本語でも遊べます。

---

Made with an AI assistant (Claude). MIT license.
