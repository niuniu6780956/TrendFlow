# 参与开发

在 Windows 安装 Git、Python 3.11 与 Python Launcher，然后克隆仓库。以下命令从仓库根目录执行。第一条安装基础依赖，第二条用临时供应商配置验证岗位与交付契约，测试期间禁用 Python socket。

```powershell
.\scripts\bootstrap.ps1
.\scripts\check-offline.ps1
```

开发机已有 Python 3.11 时，可以向安装脚本传入 `-Python` 及解释器路径。网关示例位于 [examples/gateway](examples/gateway)；其中域名专用于示例。真实接入请运行根目录中文向导，把实际模型 ID 与岗位别名绑定，密钥仅在本机隐藏输入。[配置教程](docs/model-setup-v055a1.md)

提交修复时请记录对应基线、复现步骤、影响的任务及测试结果。岗位变更需要同时检查输入输出 Schema、事实证据、权限及失败路径。真实模型回合、媒体上传和费用须单列，失败收据与离线夹具都应保留来源。

CI 运行可从干净克隆执行的岗位注册与契约子集。更广的本机 Python 回归使用 `python -m pytest -q`，完整 Node 和显式 Chrome/FFmpeg 渲染需要相应运行环境。[历史 Node 环境和测试](docs/collaboration/c3/node.md)

提交前检查暂存差异及敏感项。素材或第三方代码应提供来源、版本、许可及可再分发证明。项目自身许可待维护者选定。[许可清单](docs/public/licensing.md)
