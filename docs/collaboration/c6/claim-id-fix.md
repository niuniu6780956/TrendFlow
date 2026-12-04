# C.6 第5次审核准备与事实ID提示修复

基线 ef356d2。没有新增真实模型请求或生产尝试，审核仍 failed，第4次原始候选及收据保留。

## 原因检查

原提示使用“抽取可核查主张”“关联 fact_id”“稳定 ID”，并在输出要求中使用 claim_id，未明确说明它必须逐字复制 facts[].id。模型第四次把 F1/F2 改为 C-F1/C-F2，可能与术语歧义有关，但仅凭一次输出不能证明模型内部原因。事实输入序列化没有加前缀。输出Schema中 claim_id 是字符串，具体集合由现有语义校验核对。该校验准确阻止了不匹配ID的发布。

## 最小修复

content_reviewer 提示统一映射 facts[].id 到 claims[].claim_id，明确禁止前后缀、重编号、归一化和新建ID。示例给出正确和错误的局部JSON，并要求完整交付仍保留原字段。提交前要求ID集合与条数完全对应，无法判断的原事实仍以原ID输出 unknown，新发现问题进入 issues。

ContextBuilder 仅对 content_reviewer 在宿主请求信封中添加 required_claim_ids，从已验证的 built.inputs.facts[].id 提取，不从模型文本推断。该字段计入原上下文预算。本次实际出站预览核对该清单为 F1、F2。

## 离线证据

相关新增ID测试、原岗位契约、权限和下游预览合计51通过。追加显式JSON例子后，新增7项再通过。变更前缀、后缀、编号、遗漏、重复及新增事实的候选均可满足原JSON结构，但被未修改的语义校验拒绝。正确ID集合通过。原验证器文件逐字节未变，Schema哈希仍为 c559ca4e1067286354c4da423d6450f4588d80157ba3be1999dfd845045de992。绑定配置无变更，原双稿与五镜文件哈希和登记值一致。

## 新授权候选

[第5次机器预览](gpt-review-attempt5-preview.json)。第4次预览及真实失败记录保留。

- 单个 content_reviewer，第5次尝试，最多1次请求。
- gpt_content_reviewer / gpt-5.6-sol / relay_08f53a09 / Chat。
- max_tokens=2048，json_schema；读取60秒、任务120秒。
- 原Ada六类正式输入、v1、哈希及依赖见预览。只有提示词及实际请求内容指纹更新，模型路由、Schema和输入绑定保持一致。
- 输入Token、实际输出及费用未知，参数不是账单上限。授权尚未创建，未执行retry-task。
- 新授权后先重建逐项比对预览，确认没有新尝试，再显式重试、登记一次性许可，通过原 production run --task content_reviewer --once 入口执行。完整响应须通过原所有校验，失败保留证据并停止。
