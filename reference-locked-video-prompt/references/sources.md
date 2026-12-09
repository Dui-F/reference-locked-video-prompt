# 来源记录

## 官方文档（2026-12-08 打开原文核对）

| 编号 | 来源 | 用在哪里 |
|---|---|---|
| O1 | BytePlus ModelArk《Seedance 2.5 Prompt Guide》 https://docs.byteplus.com/docs/en/modelark/seedance-2-5-prompt-guide.md | 素材按上传顺序编号并在文字里显式绑定用途；示例 @Image1 写法；按首次出场顺序编号；时间戳以整数秒为单位；2.0 不响应时间戳只认 Shot 编号；否定控制支持字幕和音频；参考视频只用作运镜参考、不参考其画面内容的写法 |
| O2 | BytePlus ModelArk《Create video generation task API》 https://docs.byteplus.com/docs/en/modelark/create-video-generation-task-api.md | Seedance 2.5 / 2.0 的 duration 范围（[4,30] / [4,15] 或 -1）；参考图、视频、音频数量；视频与音频每段和合计时长；2.5 可只传音频、2.0 不可；音频 wav/mp3、单个 ≤15MB；不支持直接上传含真人脸的参考图或视频 |
| O3 | BytePlus ModelArk《Seedance 2.5》教程 https://docs.byteplus.com/docs/en/modelark/seedance-2-5.md | 2.5 系列能力概述（30 秒、多轮延长、更多参考素材） |
| O4 | 可灵 3.0 Omni 视频生成 API https://kling.ai/document-api/api/video/3-0-omni/video-omni.md | duration 3–15 整数；@image_1、@video_1、@元素名引用；参考视频最多 1 段、3–15.5 秒；参考图与多图元素合计 ≤7（有参考视频时 ≤4）；audio 为 native / original / off，有参考视频时不能生成原生音频；多镜头格式 |
| O5 | 可灵 3.0 Omni 文生视频 API https://kling.ai/document-api/api/video/3-0-omni/text-to-video.md | prompt ≤3072 字符（建议 ≤2500）；`shot n, m, words;` 每镜 ≤512 字符；multi_shot 为 false 时不出多镜头 |
| O6 | 可灵 4.0 使用手册 https://kling.ai/document-api/api/usage-guide/kling-4-0.md | 3–30 秒整数，默认规则；Omni 参考合计 ≤15 个素材；视频最多 5 段、每段 3–30 秒、合计 ≤30 秒；@id 引用；音色参考只指定说话人音色，不支持上传背景音乐或音效；提示词 <8000 token；参考视频只取运镜、不带入原人物和场景的示例；台词写进提示词的对口型示例 |
| O7 | 阿里云百炼 HappyWan 视频生成 API 参考（英文） https://help.aliyun.com/en/model-studio/happywan-video-generation-api-reference 与模型页 https://help.aliyun.com/en/model-studio/happywan | duration 为 [2,45] 整数或 -1；参考图 ≤50、视频 ≤10、音频 ≤10，视频与音频各合计 ≤45 秒；音频 wav/mp3、每段 2–45 秒、≤15MB；首帧尾帧与参考素材互斥；prompt ≤25000 字符，超出截断；“Image 1 / Video 1 / Audio 1” 引用 |
| O8 | 阿里云百炼 HappyWan 视频生成 API 参考（中文） https://help.aliyun.com/zh/model-studio/happywan-video-generation-api-reference | 中文引用写法“图 1”“视频 1”“音频 1”，同类素材按数组顺序分别计数 |
| O9 | 即梦 Seedance 2.0 官方页面 https://jimeng.jianying.com/tools/seedance-2-0 | 即梦网页端支持文字、图片、视频、音频参考；为每份素材写清用途 |
| O10 | 字节跳动 Seed《Seedance 2.0 正式发布》 https://seed.bytedance.com/zh/blog/seedance-2-0-%E6%AD%A3%E5%BC%8F%E5%8F%91%E5%B8%83 | 2.0 同时输入多达 9 张图、3 段视频、3 段音频 |
| O11 | 字节跳动 Seed《Introducing Seedance 2.5》 https://seed.bytedance.com/en/blog/one-take-creation-flexible-referencing-introducing-seedance-2-5 | 2.5 单次最长 30 秒；单次最多 30 张图、10 段视频、10 段音频 |

没有找到官方依据、记为 unverifiable 的项：
- 任何平台对上传音频逐音节对口型精度的承诺。
- HappyWan 提示词里时间窗写法是否被理解；duration=-1 是否等于参考音频长度。
- 可灵 3.0 Omni 与 4.0 上传台词音频文件作对口型参考。
- Seedance 2.5 / 2.0、可灵 3.0 Omni 页面的提示词长度上限。
- 即梦网页端是否能设置非整数秒时长。
- Seedance 2.5、可灵 4.0、HappyWan 对提示词里“硬切至……”的切点时间是否精确执行；HappyWan 是否把“硬切”理解为切镜。

## 第三方资料

| 编号 | 来源 | 用法 |
|---|---|---|
| S3 | 《【即梦】Seedance 2.0 使用手册》第三方整理 https://dream3d.vip/articles/seedance20-manual ，称整理自字节官方飞书手册 https://bytedance.larkoffice.com/wiki/A5RHwWhoBiOnjukIIw6cu5ybnXQ （需要登录，2026-12-08 打不开） | 即梦中文 @图片1 / @视频1 / @音频1 写法与“混合输入总上限 12 个文件”只作参考，记 unverifiable |

## 方法来源

| 编号 | 来源 | 用法与证据级别 |
|---|---|---|
| S1 | 一条 21.13 秒、9:16、真人写实 KTV 手机生活流对口型中文提示词（约 4500 字符），使用者提供，2026-12-08 收到；使用者说跑在 HappyWan 上、效果不错。没有成片、没有可用率数据 | 13 个模块的结构和示例句；n=1，原文不随包分发 |
| S1m | S1 原文密度实测（作者用脚本数，2026-12-08）：去掉空白 4372 字 / 21.13 秒 ≈ 每秒 207 字；时间轴 10 段，1.0–3.5 秒，平均 2.1 秒，含 3 个 1 秒以下子窗口；时间轴部分约 2227 字（约每秒 105 字） | 原文密度的字数目标（每秒 200–230，下限 180）与分段长度（1.5–3 秒）；n=1，非统计 |
| S2 | 对 S1 的结构化拆解（13 模块、7 条写法技巧、写作流程、“每句都是摄像机能拍到的物理事实”的自检标准），2026-12-08 | 模块规格第 1–3 节的框架；分析文字，没有成片验证 |
| X1 | Seedance 2.5 实测：一个 15 秒仙侠双人对打创意，三版提示词、两次成片复核（切点数量、冻结、兵器与书页文字），2026-12-07 | 已知坑 1–4；只有一个题材、一个模型、两次成片，修正写法没有验证有效 |
| S4 | 一条 45 秒、16:9、真人写实多镜头硬切情感剧情中文提示词（深夜客厅，醉后挽留与反向亲吻，两位明确成年的人物），使用者提供，2026-12-09 收到；没有说明跑在哪个平台，没有成片、没有可用率数据 | 镜头结构“多镜头硬切”、扩展模块 14–17、多镜头正文顺序与结尾四段、关键接触的小数秒时间点；n=1，原文不随包分发 |
| S4m | S4 实测（作者用脚本数，2026-12-09）：去掉空白 7369 字 / 45 秒 ≈ 每秒 164 字；前置段约 2062 字；时间轴 21 个窗口，0.7–3.6 秒，平均 2.1 秒，13 处硬切、14 个镜头，约 4783 字（约每秒 106 字）；结尾四段约 524 字 | 多镜头的字数算法（前置段 + 每秒）和每窗 4 秒上限；与 S1m 合看是 n=2，非统计 |
| P1 | precision-video-prompt 3.4.0 的对口型生活流方法与平台核对记录（2026-12-07/08） | 交叉核对平台事实；本 Skill 的平台条目已重新打开官方原文核对 |

## 仍需实测

1. 13 模块全写的提示词是否比只写关键模块更稳定（同题对照，各生成 2 次以上）。
2. 对口型在 Seedance 2.5、HappyWan 上的实际精度；整数秒音频与小数秒音频的差异。
3. 难动作写成整数秒窗口内的因果链，与拆到 1 秒以下子窗口，哪个更少穿帮。（原文密度默认把最关键的 1–2 个动作拆到 1 秒以下写进正文，这是使用者的决定，没有对照数据。）
4. 参考视频只取运镜时，原视频人物或场景混入的频率。
5. 图片锁长相 + 文字锁服装 与 图片同时锁长相和服装 的差异。
6. 设备缺陷描述各项的作用，哪些可以删。
7. 已知坑的正面写法在生活流题材上是否同样有效（X1 是动作题材）。
8. 原文密度（每秒 200–230 字、每段重述七项状态）与精简在同题上的可用率对照；字数更高是否真的更稳没有测过。
9. 多镜头硬切在各平台的切点精度、镜头数和越轴频率；空间坐标段是否真的减少左右翻转。
10. 接触几何写法（距离、对齐、错开、哪片嘴唇接触哪片）与只写“亲吻”的同题对照。
11. 发声段（音量比例、气声、辅音弱化）对平台生成人声的实际影响。
12. 多镜头字数算法（前置段 + 每秒约 105–130 字）是否合适；一镜到底超过 30 秒时，每秒 200–230 字的线性目标按两条样本推算可能偏高，是否改成同样的算法需要使用者决定。
