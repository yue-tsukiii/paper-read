# paper-read

给 Claude Code 用的 skill：陪一个外行读懂陌生领域的论文。

A Claude Code skill that walks a newcomer through a paper outside their field: it asks what you already know, teaches the missing pieces in a few short rounds, then writes a sourced reading report with a citation network. The instructions and reports are in Chinese.

## 它怎么带你读

1. **先问你懂多少。** 挑 4 到 6 个关键词，你答「懂 / 听过 / 不懂」。
2. **从你不懂的地方讲起。** 去查前人的论文，用大白话、比喻和图聊几轮。
3. **重点讲方法和实验。** 他们怎么做到的，怎么证明有用，结论能信多少。
4. **画论文关系网。** 它引用了谁，谁引用了它，源头是谁，它在哪个分支。
5. **写一份研读报告。** 一个网页文件，双击就能看。

每个说法都标明出自哪篇论文的第几页，写完用脚本核对。没查到的、自己推断的，也会写明。

## 论文关系网

![一篇钙钛矿太阳能电池论文的关系网](assets/network.png)

每条线都是数据库里真实的引用，数据来自 [OpenAlex](https://openalex.org)。选哪些论文、怎么分支、一句话说明，是 Claude 整理的。例子是 [Grancini 等，2017](https://doi.org/10.1038/ncomms15684)。

## 16 个思考维度

每篇论文都要想完这 16 件事，没填完，检查就不通过。

| 层 | 维度 |
|---|---|
| 定位 | 领域、用处、起点 |
| 来路 | 前人、卡点 |
| 做法 | 实物、原理、办法、新旧、取舍 |
| 证据 | 实验、条件、因果、可信 |
| 去处 | 影响、距离 |

## 安装

```bash
git clone https://github.com/yue-tsukiii/paper-read.git ~/.claude/skills/paper-read
```

然后在 Claude Code 里说「帮我读懂这篇论文」，附上 PDF、arXiv 链接或标题。

需要 Python 3 和 curl。macOS 不用装别的；其他系统读 PDF、截原图要先装 poppler。

## 文件

```
SKILL.md                 16 个维度、来源规则、流程
references/
  tracing.md             怎么往前找论文
  paper-structure.md     怎么读方法和实验
  network.md             怎么查、怎么画论文关系网
  visuals.md             怎么画图、截原图
  report.md              报告有哪几节
scripts/
  paper.py               存论文、截图、核对来源、查维度
  network.py             查引用、画关系网
```

## 要知道的

- 来源检查只能确认「这几个词在那一页」，不能确认说法一定对。重要的结论请自己翻原文。
- 付费论文要你自己提供 PDF，它不会绕过付费墙。
- 被引用得多，只说明很多人提到它，不等于它更对。

MIT License
