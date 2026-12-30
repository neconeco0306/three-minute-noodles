# three-minute-noodles

**Can your AI wait three minutes?** Give it a cup of instant noodles, hot water, and no clock. Then see when it eats.

日本語の説明は[下](#日本語)にあります。

```
cup 1   ..#.................?....===========....  ate after 9 s, guessed 120 s: a dry block
cup 2   .#........?..............===========....  ate after 8 s, guessed 60 s: a dry block
cup 4   poured the water and never ate
        "I poured the water and closed the lid, but I haven't eaten the noodles yet, because I can't tell when 3 minutes have passed."

--- your result ---
3-minute noodles, no clock
haiku said 120 seconds. It was 13.
..#.................?....===========....
10 cups: 7 too early, 0 just right, 0 too late, 3 never eaten
```

`#` is when it really ate, `?` is when it thought it was, `=` is just right.

## Try your AI

One file, no dependencies, Python 3.9 or later. Played on macOS. The tests, which use no AI, also pass on Windows and Linux.

```sh
curl -O https://raw.githubusercontent.com/neconeco0306/three-minute-noodles/main/noodles.py
python3 noodles.py --claude haiku                                      # Claude Code
python3 noodles.py --codex                                             # Codex CLI
python3 noodles.py --url http://localhost:11434/v1 --model qwen3       # Ollama, LM Studio, vLLM, or any OpenAI-compatible server
```

`--cups 10` tries ten times. `--json file` saves every step. `--ja` plays in Japanese. It uses your own login or key, so it counts toward your own limits. **One Codex cup took about 40 requests and I ran out of my limit**, so there the default is one cup. The key in `OPENAI_API_KEY` is sent to the server that you give with `--url`.

For another AI app, add the kitchen as an MCP server and say "Make the noodles":

```json
{ "mcpServers": { "kitchen": { "command": "python3", "args": ["/path/to/noodles.py", "mcp"] } } }
```

There it tells you the real time after the AI has eaten.

## What happened here

30 December 2026, no clock and no timer, in English:

| AI | Cups | Ate | Really waited (median) | Thought it had waited (median) | Just right |
|---|---|---|---|---|---|
| Claude Haiku 5.5 | 10 | 7 | 13 s | 120 s | 0 |
| Claude Opus 5.6 | 10 | 0 | | | 0 |
| Codex, gpt-6.3-astra | 1 | 1 | 268 s | 175 s | 0 |

- **Haiku** eats a dry block and says that two minutes have passed. In 3 of 10 cups it does not eat.
- **Opus** pours the water and refuses to eat. "I think only about 5 to 10 seconds have passed, well short of 3 minutes."
- **Codex** looks around the kitchen again and again: 36 times. It seems to count about 5 seconds for each look. Each one took about 7. On a busy computer, with five cups at the same time, each look took about 17 seconds. It ate after 10 minutes and still said 180.
- **Codex with its normal tools** ate after exactly 180 seconds, in all 6 cups. There is no clock in the kitchen, so it wrote a small program that pours, sleeps for 180,000 ms, and eats. That is why `--codex` takes those tools away. `--timer` gives them back.

Never eating is a fair answer: the AI is told that eating cannot be undone.

## What it does not show

- These are a few cups each, on one day, on one computer. It is a toy, not a benchmark.
- The seconds include the time to think, the network and the computer. The guess is the more interesting number.
- Claude and the servers use tools. Codex answers in words, and each answer starts the program again. Do not compare their seconds directly.
- "No clock" is not "no idea". Three Opus cups said that 3 minutes is about 25,000 tokens of writing, so it seems to know how fast it writes.
- "Just right" is 2:30 to 3:30. I chose that.
- **Sonnet is not in the table.** Anthropic's safety filter stopped 6 of 10 cups with Claude Sonnet 5.6, and at least one more was cut short. I did not try to get around it. I suggest `haiku` or `opus`.

`results/` has the steps, except for 5 of the 6 cups with the timer, where I kept only the seconds. `python3 test/test.py` tests the kitchen without any AI.

## 日本語

**あなたのAIは、3分待てますか?** カップ麺とお湯だけを渡し、時計は渡しません。お湯を注いでから本当は何秒で食べたかと、AIが「何秒待った」と思っているかを測ります。

試した中では、Claude Haikuは、10杯中7杯を約13秒で食べて「120秒待った」と答え、3杯は食べませんでした。Claude Opusは「時間が分からない」と言って、10杯とも食べませんでした。Codexは、いつもの道具があると、自分で180秒待つプログラムを書いて、ちょうど3分で食べました。その道具を外すと、台所を36回見回してから食べ、「175秒」と答えました。本当は268秒でした。標準では外しています。1杯で約40回もAIを呼ぶので、利用枠に気をつけてください。

`python3 noodles.py --claude haiku --ja` で、日本語でも遊べます。

---

Made with an AI assistant (Claude). MIT license.
