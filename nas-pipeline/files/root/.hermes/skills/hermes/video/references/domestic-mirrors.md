# Domestic Mirror Reference (国内镜像汇总)

NAS/宿主机网络受限，以下镜像为已验证可用的国内加速地址。

## Package Registries

| 工具 | 镜像源 |
|------|--------|
| pip | `https://mirrors.tuna.tsinghua.edu.cn/pypi/web/simple` |
| npm | `https://registry.npmmirror.com` |
| conda | `https://mirrors.tuna.tsinghua.edu.cn/anaconda/` |

## AI/ML

| 服务 | 镜像源 | 设置方式 |
|------|--------|----------|
| HuggingFace Models | `https://hf-mirror.com` | `HF_ENDPOINT=https://hf-mirror.com` |
| HuggingFace offline mode | — | `HF_HUB_OFFLINE=1` |

## GitHub / Docker / 系统

| 类型 | 镜像/代理 |
|------|-----------|
| GitHub releases | `https://ghproxy.com/` 前缀 |
| Docker | `https://docker.mirrors.ustc.edu.cn` |
| APT | `https://mirrors.tuna.tsinghua.edu.cn/debian/` |
