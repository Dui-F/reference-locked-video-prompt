# reference-locked-video-prompt（v1.3.0）

参考素材锁定的写实 / 生活流 AI 视频提示词 Agent Skill。把一句创意加上参考素材（图片、音频、视频及其组合）写成超详细、全变量锁定的视频提示词，镜头结构可选**一镜到底**（默认）或**多镜头硬切**。

- 给每个参考素材分配锁定角色（长相、服装、运镜、声音等），处理对口型、卡点音频和组合优先级。
- 按 13 个基础模块和 4 个扩展模块（表演状态、发声与台词、空间坐标与摄影轴线、接触几何）逐项写死可见变量。
- 按 Seedance 2.5 / 2.0（即梦）、可灵 3.0 / 4.0、HappyWan 的引用写法、多镜头写法和时长上限改格式。
- 缺参数用默认值，只记在参数与默认值表和正文外的一句话说明里。
- 每次输出三样：可粘贴的提示词、参数与默认值表、模块自检清单。
- 只交付提示词，不生成视频。

## 目录结构

```text
reference-locked-video-prompt/          技能文件夹
├── SKILL.md                            入口与执行流程
├── assets/
│   ├── prompt-template.md              提示词模板
│   └── output-template.md              输出模板
├── references/
│   ├── module-spec.md                  模块规范
│   ├── reference-handling.md           参考素材处理
│   ├── platform-syntax.md              各平台写法与时长上限
│   ├── examples.md                     示例
│   ├── pitfalls.md                     已知坑
│   └── sources.md                      来源
└── scripts/
    ├── check_prompt.py                 提示词自检脚本（Python 3.10+，只用标准库）
    └── tests/test_check_prompt.py      自检脚本的测试
```

## 安装

把仓库里的 `reference-locked-video-prompt/` 文件夹整个复制到你的 Agent 的技能目录，例如 `~/.agents/skills/` 或 `~/.claude/skills/`。也可以在本仓库的 Releases 页面下载 `reference-locked-video-prompt-1.3.0.zip`，解压后同样把这个文件夹放进技能目录。

自检脚本（可选）：

```bash
python3 reference-locked-video-prompt/scripts/check_prompt.py <提示词文件>
cd reference-locked-video-prompt && python3 -m unittest discover -s scripts/tests
```

## 使用示例

> 用 reference-locked-video-prompt，写一段 20 秒、16:9、多镜头硬切的火车站成年情侣告别，平台 Seedance 2.5，@图片1 是女主参考。
