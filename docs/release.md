# 自动发版

工作流固定使用 Godot 4.7.0 与同版本官方导出模板。由 `main` 的 `push` 事件启动，只在 GitHub API 确认该 SHA 恰好等于本仓库一个已合入 `main` 的 PR 的 `merge_commit_sha`，且该 SHA 属于 `origin/main` 时，才并行导出 Web 和 Android。直接推送普通提交只做门禁检查，不构建、不发版；关闭未合并的 PR 不发版。不使用 PR 源分支，不在普通 PR 检查中读取发布密钥。

公开仓库保留 GitHub 的 [`pull_request_target` 默认保护](https://docs.github.com/actions/reference/security/securely-using-pull_request_target#default-policy-for-pull_request_target)，无需为自动发版放行该事件。不要强推 `main`，否则基于 Git 第一父链提交数的 Web 部署版本和 Android `versionCode` 不再保证递增。同一 SHA 重跑得到同一版本号；Android `versionName` 来自 `project.godot`。

- **Web**：GL Compatibility、无多线程或原生扩展。输出 `web-dist` 整站和 `web-zip` ZIP；部署作业探活 `/_deploy/health` 后，通过 HTTPS PUT 将 ZIP 发到 `/_deploy/api/v1/projects/godot-tech-validation`，以合并 SHA 和第一父链提交数标记版本。`stale` 表示服务已保留较新的版本，不代表本次 SHA 已上线。
- **Android**：包名 `io.github.wangxu627.godottechvalidation`，ARM64 APK，使用 Godot 的 Android 16（API 36）标准模板，不需要 Gradle、NDK 或第三方 Android 插件。构建仅生成未签名中间文件，随后使用正式密钥和 Build-tools 36.0.0 签名；签名、16 KiB 对齐、包名和版本全部验证通过才上传 APK。不要更改已有安装的包名或签名证书，否则不能覆盖升级。
- **GitHub Release**：两个构建均成功后，按 `build-<完整 SHA>` 创建或补齐草稿，上传 `godot-tech-validation-web.zip`、`godot-tech-validation-android.apk`、`SHA256SUMS.txt` 后转为正式 Release；已发布的同 SHA Release 不覆盖。在线 Web 部署和 GitHub Release 相互独立：Android 签名失败不阻止 Web 部署，Web 部署失败也不影响已构建资产的 Release。

## 首次启用前配置

| 位置 | 名称 | 用途 |
| --- | --- | --- |
| Web 部署服务 | 项目 `godot-tech-validation` | 注册项目及独立令牌，确认 GitHub runner 可通过 HTTPS 探活。 |
| GitHub Actions 仓库变量 | `WEB_DEPLOY_ORIGIN` | `https://host[:port]`，不能包含项目路径或尾部斜杠。 |
| GitHub Actions 仓库密钥 | `WEB_DEPLOY_TOKEN` | 与服务端项目对应的 64 位小写十六进制令牌。 |
| GitHub `release` Environment 密钥 | `ANDROID_KEYSTORE_BASE64` | 正式 keystore 文件的单行 Base64，不是文件路径。 |
| 同上 | `ANDROID_KEYSTORE_ALIAS` | 正式私钥别名。 |
| 同上 | `ANDROID_KEYSTORE_PASSWORD` | keystore 与私钥使用的同一密码。 |

建议将 `release` Environment 的部署分支限制为 `main`。不要把令牌、签名文件或密码写进仓库或日志。缺失签名密钥时，CI 不会生成临时签名。配置确认后才将发版工作流合入 `main`；若首次合入没有自动触发，可在 Actions 手动运行 **Release Web and Android** 并选择 `main`，它只构建触发时的 `main` 提交，不接受手填 SHA。配置修复后，重跑原运行可重试同一 SHA；工作流代码修复则需要新的运行。

首次正式运行后，核对 Web 部署作业返回 `deployed` 或当前 SHA 对应的 `unchanged`，在 HTTPS 的 `/godot-tech-validation/` 打开页面并确认 `.wasm` 的 MIME 为 `application/wasm`、界面可交互。对下载的 Release 资产运行 `sha256sum -c SHA256SUMS.txt`，在 ARM64 真机验证 APK 安装和启动；如有上一版，再验证覆盖升级。

## 本地验证

安装 `jq`，然后运行 `python3 -m unittest discover -s tests -p 'test_*.py' -v`。安装 Godot 4.7 和官方模板后，运行 `python3 tools/export.py Web`（可指定 `--godot /path/to/godot`）。设好 `JAVA_HOME`、`ANDROID_HOME` 并安装 Android Build-tools 36.0.0 后，可运行 `python3 tools/export.py Android` 验证未签名 APK；本地签名验证请使用一次性测试密钥，再运行 `python3 tools/android_signing.py --build-tools "$ANDROID_HOME/build-tools/36.0.0"`。导出使用新的 `build/web` 或 `build/android`，重跑前先移走对应的旧目录。
