# Kubernetes 服务架构与调用关系图

**生成日期**: 2026-05-07
**集群**: gzbh-intel023.gzbh.baidu.com (10.36.250.28)
**K8s 版本**: v1.20.15 | **单节点集群**: control-plane + master + node
**Pod 网络**: 10.234.0.0/24 (Flannel VXLAN) | **Service 网络**: 10.233.0.0/16

---

## 目录

1. [全局架构总览](#1-全局架构总览)
2. [外部流量入口](#2-外部流量入口)
3. [AI 平台层 (ai-apaas)](#3-ai-平台层-ai-apaas)
4. [AI 基础平台层 (default)](#4-ai-基础平台层-default)
5. [基础设施层](#5-基础设施层)
6. [数据存储层](#6-数据存储层)
7. [服务间调用关系矩阵](#7-服务间调用关系矩阵)
8. [命名空间全景](#8-命名空间全景)
9. [关键数据流](#9-关键数据流)
10. [异常服务清单](#10-异常服务清单)

---

## 1. 全局架构总览

```
                                    ┌─────────────────────────────────┐
                                    │       外部用户 / 客户端          │
                                    │     *.gzbh-intel023.gzbh.deepy.cn │
                                    └──────────────┬──────────────────┘
                                                   │
                                                   ▼
                               ┌───────────────────────────────────────┐
                               │    nginx (host:80/443)                │
                               │    宿主机端口 → Ingress Controller     │
                               └──────────────┬───────────────────────┘
                                              │
                                              ▼
                         ┌───────────────────────────────────────────────┐
                         │  ingress-nginx-controller (10.233.14.68)     │
                         │  27 Ingress 规则 → 按 Host+Path 路由         │
                         └──┬──────────┬──────────┬──────────┬─────────┘
                            │          │          │          │
              ┌─────────────┘          │          │          └─────────────┐
              ▼                        ▼          ▼                        ▼
     ┌──────────────────┐   ┌──────────────────┐   ┌──────────────┐   ┌──────────┐
     │   ai-apaas 服务   │   │  default 平台服务  │   │  ai-sso      │   │ istio    │
     │   (Copilot/RAG/  │   │  (AI Base/BML/    │   │  Braum 认证  │   │ Mesh     │
     │    Workflow/DB)   │   │   Qianfan/Infra)   │   │              │   │          │
     └────────┬─────────┘   └────────┬─────────┘   └──────────────┘   └──────────┘
              │                       │
              └───────────┬───────────┘
                          │
                          ▼
          ┌───────────────────────────────────────────────┐
          │            K8s Service Mesh                    │
          │        ClusterIP: 10.233.0.0/16                │
          │        服务间通过 ClusterIP 通信                │
          └───────────────────┬───────────────────────────┘
                              │
                              ▼
          ┌───────────────────────────────────────────────┐
          │              Pod 网络 (flannel)                 │
          │           10.234.0.0/24 (~170 Pods)            │
          │   所有 Pod 运行在同一物理节点 (单节点集群)        │
          └──┬──────────┬──────────┬──────────┬───────────┘
             │          │          │          │
             ▼          ▼          ▼          ▼
       ┌────────┐ ┌────────┐ ┌────────┐ ┌──────────────┐
       │PostgreSQL│ │Redis   │ │MongoDB │ │  GlusterFS   │
       │ :5432   │ │:6379   │ │:27017  │ │  (分布式存储) │
       └────────┘ └────────┘ └────────┘ └──────────────┘
             │          │          │          │
             ▼          ▼          ▼          ▼
       ┌───────────────────────────────────────────────┐
       │              本地 SSD / 持久卷                  │
       │         GlusterFS CSI + Local Path             │
       └───────────────────────────────────────────────┘
```

---

## 2. 外部流量入口

### 2.1 入口架构

```
外部用户 ──HTTPS──> nginx:443 ──> ingress-nginx-controller:80/443 ──> Service ──> Pod
                    (宿主机)         (ClusterIP 10.233.14.68)
```

所有外部流量经过单一入口 `ingress-nginx-controller`，通过 27 个 Ingress 资源按域名 + 路径路由到不同后端服务。

### 2.2 域名体系

| 域名模式 | 用途 | 覆盖服务数 |
|---------|------|-----------|
| `ab3.gzbh-intel023.gzbh.deepy.cn/*` | 统一入口域名 | ~25 个 Ingress |
| `aibase-usercenter.gzbh-intel023.gzbh.deepy.cn` | 用户中心独立域名 | 1 个 |
| `iregistry.baidu-int.com` | 镜像仓库 | 1 个 |

### 2.3 Ingress 路由映射表

| Ingress 名称 | 命名空间 | 后端 Service | 端口 |
|-------------|---------|-------------|------|
| `ai-base-ingress` | default | 多个 backend（~95 hosts） | 80 |
| `qianfan-ingress` | default | 多个 backend（~20 hosts） | 80, 443 |
| `qianfan-pro-fe` | default | qianfan-pro-fe | 80 |
| `easydata-ingress` | default | 多个 backend | 80 |
| `portal-ingress` | default | portal-fe + 其他 | 80 |
| `ab-api` | ai-apaas | 多个 backend | 80, 443 |
| `appbuilder-ingress` | ai-apaas | appbuilder-fe + appbuilder-docs-fe | 80 |
| `mcp-ingress` | ai-apaas | mcp-service + mcp-executor + 其他 | 80, 443 |
| `minio-ingress` | ai-apaas | s3-proxy-server + minio-proxy | 80 |
| `ai-sso` | ai-sso | braum | 80, 443 |
| `ai-station-aiagent` | default | ai-station-server | 80 |
| `ai-station-server` | default | ai-station-server | 80 |
| `ai-station-workflow` | default | ai-station-server | 80 |
| `aibase-usercenter` | default | aibase-user-center | 80, 443 |
| `bml-obj-server` | default | bml-object-server | 80, 443 |
| `bml-object-ingress` | default | bml-object-server | 80 |
| `codelab-ingress` | default | cluster-agent | 80 |
| `codelab-notebook` | default | cluster-agent | 80 |
| `dae-spark` | default | ? | 80 |
| `idaas-bos` | default | idaas-nginx | 80 |
| `mariana-static` | default | easydata-mariana | 80 |
| `navi-guard` | default | navi-guard | 80 |
| `nginx-dae` | default | ? | 80 |
| `prompt-engine-ingress` | default | prompt-engine | 80, 443 |
| `loki-ing` | loki-system | loki-stack | 80 |
| `nara-web` | nara-llm | nara-web | 80, 443 |
| `distribution-ingress` | tianniu | docker-distribution | 80, 443 |

---

## 3. AI 平台层 (ai-apaas)

### 3.1 Copilot 引擎集群

```
                        ┌─────────────────────────────────────┐
                        │       copilot-engine-web             │
                        │       NodePort 3300:8186             │
                        │      Pod: 10.234.0.2                 │
                        └──────────┬──────────────────────────┘
                                   │ HTTP
                    ┌──────────────┼──────────────┐
                    ▼              ▼              ▼
          ┌─────────────┐ ┌─────────────┐ ┌──────────────┐
          │copilot-     │ │copilot-     │ │copilot-engine│
          │engine-api   │ │engine-worker│ │-memory-worker│
          │:8080        │ │:8080        │ │:8080         │
          │10.233.4.57  │ │10.233.15.215│ │10.233.5.174  │
          └──────┬──────┘ └──────┬──────┘ └──────┬───────┘
                 │               │               │
                 ▼               ▼               │
          ┌──────────────┐ ┌──────────┐          │
          │xma-embedding │ │xma-proxy │          │
          │-reranker     │ │:8080     │          │
          │:8080         │ │10.233.0. │          │
          │10.233.7.185  │ │133       │          │
          └──────────────┘ └──────────┘          │
                 │               │               │
                 └───────────────┼───────────────┘
                                 ▼
                    ┌─────────────────────┐
                    │   RAG 队列服务集群    │
                    │                     │
                    │ ┌─────────────────┐ │
                    │ │rag-task-llm-    │ │
                    │ │queue-worker:8080│ │
                    │ │10.233.15.212    │ │
                    │ └─────────────────┘ │
                    │ ┌─────────────────┐ │
                    │ │rag-task-non-llm │ │
                    │ │queue-worker:8080│ │
                    │ │10.233.0.105     │ │
                    │ └─────────────────┘ │
                    │ ┌─────────────────┐ │
                    │ │rag-schedule-    │ │
                    │ │runner-worker:8080│ │
                    │ │10.233.3.2      │ │
                    │ └─────────────────┘ │
                    │ ┌─────────────────┐ │
                    │ │rag-single-      │ │
                    │ │slicing-queue:8080│ │
                    │ │10.233.6.213    │ │
                    │ └─────────────────┘ │
                    └─────────────────────┘
```

**Copilot Engine 数据流**:

```
用户请求 → copilot-engine-web(3300)
         → copilot-engine-api(8080)
               → xma-embedding-reranker (语义检索重排序)
               → xma-proxy (LLM 代理)
               → RAG 队列服务
                     → rag-task-llm-queue-worker (LLM 调用)
                     → rag-task-non-llm-queue-worker (文档处理)
         → copilot-engine-worker (后台任务)
         → memory-service (会话记忆)
```

### 3.2 智能体开发平台 (AGI Dev Platform)

```
                    ┌─────────────────────────────────┐
                    │     agi-dev-platform-api          │
                    │     NodePort 5001:8902            │
                    │     Pod: 10.234.0.24              │
                    └──────────┬──────────────────────┘
                               │
         ┌─────────────────────┼─────────────────────┐
         ▼                     ▼                     ▼
┌──────────────────┐ ┌──────────────────┐ ┌──────────────────┐
│beat-worker       │ │default-worker    │ │compute-score-    │
│10.234.0.147      │ │CrashLoopBackOff  │ │worker 10.234.0.169│
│(Running)         │ │10.234.0.150      │ │(Running 10053×   │
└──────────────────┘ └──────────────────┘ │ 重启)            │
                                          └──────────────────┘
┌──────────────────┐ ┌──────────────────┐ ┌──────────────────┐
│draft-export-     │ │import-worker     │ │template-analyze- │
│worker            │ │CrashLoopBackOff  │ │worker            │
│CrashLoopBackOff  │ │10.234.0.139      │ │CrashLoopBackOff  │
│10.234.0.110      │ └──────────────────┘ │10.234.0.108      │
└──────────────────┘                      └──────────────────┘
┌──────────────────┐
│high-latency-     │
│worker            │
│CrashLoopBackOff  │
│10.234.0.168      │
└──────────────────┘
```

**注意**: AGI Dev Platform 有 6 个 worker 中有 5 个处于 CrashLoopBackOff，仅有 beat-worker 正常运行，表明存在严重的代码或配置问题。

### 3.3 文档检索服务 (Doc Search)

```
┌──────────────┐     ┌──────────────┐     ┌─────────────────┐
│ doc-search   │     │ doc-search   │     │   parser-ocr     │
│ -api:8080    │────>│ -worker:8080 │     │   :8557          │
│ 10.233.11.80 │     │ 10.233.0.124 │     │   10.233.2.107   │
└──────────────┘     └──────┬───────┘     └─────────────────┘
                            │              ┌─────────────────┐
                            │              │  xmind-parser    │
                            └──────────────│  :8356           │
                                           │  10.233.11.32    │
                                           └─────────────────┘
```

### 3.4 MCP 服务

```
┌──────────────┐     ┌──────────────────┐
│  mcp-service  │<───>│  mcp-executor    │
│  :8080        │     │  :8080           │
│  10.233.5.113 │     │  10.233.15.24    │
└──────┬───────┘     └──────────────────┘
       │
       ▼
┌──────────────────┐
│  sandbox-master   │
│  10.233.10.209    │
└──────────────────┘
       │
       ▼
┌──────────────────┐
│  sandbox-worker   │
│  (headless svc)   │
└──────────────────┘
```

### 3.5 AI Station MCP (aista-default)

```
┌────────────────────────────────────┐
│ station-ais-mcpserver-xcsg-m0      │
│ 10.233.9.72:8000                   │
│ station-ais-mcpserver-xcsg-m0-m0   │
│ 10.233.7.118:8000                  │
└────────────────────────────────────┘
```

### 3.6 AppBuilder

```
┌──────────────────┐     ┌──────────────────────┐
│ appbuilder-fe     │     │ appbuilder-docs-fe   │
│ ClusterIP:8092    │     │ NodePort 8093:8082    │
│ 10.233.7.15       │     │ 10.233.15.199        │
└──────────────────┘     └──────────────────────┘
         │
         ▼
┌──────────────────────────────────────────────────┐
│ Ray Cluster (分布式计算后端)                       │
│                                                   │
│ ray-cluster-appbuilder-ray-cluster-head:10001     │
│   → ray-cluster-head-nodeport-svc:8265            │
│   → ray-cluster-workergroup-worker (Pod)          │
└──────────────────────────────────────────────────┘
```

### 3.7 其他 ai-apaas 服务

| 服务名 | ClusterIP | 端口 | 功能 |
|-------|-----------|------|------|
| `workflow-api` | 10.233.9.201 | 8080 | 工作流 API |
| `workflow-worker` | 10.233.10.253 | 8080 | 工作流执行器 |
| `db-search` | 10.233.5.161 | 8080 | 数据库搜索 |
| `db-ui` | 10.233.8.65 | 8301:8710 | 数据库管理 UI |
| `file-server` | 10.233.3.241 | 8080 | 文件服务 |
| `jobmanager` | 10.233.12.151 | 5890:8590 | 作业管理 |
| `code-manager` | 10.233.2.221 | 8001 | 代码管理 |
| `code-runner` | 10.233.10.243 | 8110,8121,8122 | 代码运行沙箱 |
| `tag-agi` | 10.233.3.74 | 8365 | AGI 标签 |
| `url-adapter` | 10.233.5.87 | 5051 | URL 适配 |
| `cloud-hub` | 10.233.13.10 | 8110:8110 | 云中心 |
| `yf-lite` | 10.233.11.129 | 8124:8017 | 轻量版 |
| `next-gen-dte` | 10.233.3.7 | 8080:8081 | 下一代 DTE |
| `s3-proxy-server` | 10.233.13.37 | 8080 | S3 代理 |
| `s3-proxy-server-nginx` | 10.233.5.137 | 8080 | S3 代理 Nginx |

---

## 4. AI 基础平台层 (default)

### 4.1 AI Base 平台

```
                         ┌──────────────────────┐
                         │    aibase-fe          │
                         │    ClusterIP:8082     │
                         │    10.233.9.175       │
                         └──────────┬───────────┘
                                    │
                                    ▼
                         ┌──────────────────────┐
                         │    aibase-backend      │
                         │    ClusterIP:8101      │
                         │    10.233.0.243        │
                         └──┬───────┬──────┬────┘
                            │       │      │
              ┌─────────────┘       │      └──────────────┐
              ▼                     ▼                     ▼
    ┌─────────────────┐   ┌──────────────┐   ┌──────────────────┐
    │ aibase-          │   │ aibase-      │   │ aibase-user-     │
    │ authorization-   │   │ console-hub  │   │ center           │
    │ server           │   │ :8081        │   │ NodePort         │
    │ :8281,:8282      │   │ 10.233.11.156│   │ 8082:8681        │
    │ 10.233.0.2       │   └──────────────┘   │ 10.233.4.176     │
    └─────────────────┘                       └──────────────────┘
                                                    │
              ┌─────────────────────────────────────┘
              ▼
    ┌─────────────────┐
    │ aibase-idaas     │
    │ NodePort         │
    │ 8667:8667        │
    │ 10.233.11.58     │
    └─────────────────┘
```

**AI Base 数据流**:

```
用户 → Ingress → aibase-fe(8082) → aibase-backend(8101)
       → aibase-authorization-server(8281) [认证]
       → aibase-user-center(8082) / aibase-idaas(8667) [用户]
       → aibase-console-hub(8081) [控制台]
       → aibase-approval(8083) [审批]
       → aibase-scheduler-job(8526) [调度]
```

### 4.2 BML 平台

```
                    ┌────────────────────────────────────┐
                    │           bml-scheduler              │
                    │           ClusterIP:8234              │
                    │           10.233.6.247               │
                    │           bml-scheduler-webhook:8235  │
                    └──┬──────┬──────┬──────┬─────────────┘
                       │      │      │      │
         ┌─────────────┘      │      │      └─────────────┐
         ▼                    ▼      ▼                    ▼
┌───────────────┐   ┌────────────┐   ┌────────────┐   ┌──────────────┐
│ bml-image     │   │bml-object  │   │bml-resource│   │bml-unified-  │
│ :8086         │   │-server     │   │:8448       │   │storage       │
│ 10.233.14.218 │   │NodePort    │   │10.233.7.104│   │:8813,:8269   │
└───────────────┘   │8868:8868   │   └────────────┘   │10.233.6.214  │
                    │10.233.1.226│                     └──────────────┘
                    └────────────┘
                         │
                         ▼
                    ┌──────────┐
                    │bml-audit │
                    │:8183     │
                    │10.233.1.235
                    └──────────┘
```

**BML 数据流**:

```
用户 → Ingress → bml-scheduler(8234)
       → bml-image(8086) [镜像管理]
       → bml-object-server(8868) [对象存储]
       → bml-resource(8448) [资源管理]
       → bml-unified-storage(8813) [统一存储]
       → bml-audit(8183) [审计]
```

### 4.3 IDaaS 认证体系

```
                    ┌──────────────┐
                    │  idaas-nginx  │
                    │  :8676        │
                    │  10.233.6.168 │
                    └──────┬───────┘
                           │
                           ▼
                    ┌──────────────┐
                    │  idaas-hestia │
                    │  :8483,:8484  │
                    │  10.233.1.248 │
                    └──────────────┘
                           │
                           ▼
                    ┌──────────────┐
                    │  aibase-idaas │
                    │  (ai-apaas)   │
                    └──────────────┘
```

### 4.4 Qianfan 平台

```
┌──────────────────────┐     ┌──────────────────────────┐
│  qianfan-pro-fe      │     │  qianfan-pro-fe-lite      │
│  ClusterIP:8080      │     │  ClusterIP:8080           │
│  10.233.12.118       │     │  10.233.12.94             │
└──────────────────────┘     └──────────────────────────┘
         │
         ▼
┌──────────────────────────────────────────────┐
│  Ingress 路由 (qianfan-ingress, ~20 hosts)   │
│  → 各种 Qianfan 后端服务                      │
└──────────────────────────────────────────────┘
```

### 4.5 AI Station

```
┌────────────────────┐     ┌──────────────────────┐
│  ai-station-etcd    │     │  ai-station-server    │
│  ClusterIP:2379     │     │  :8090                │
│  10.233.0.148       │     │  10.233.8.35          │
│  (3 Pod 集群)        │     └──────────┬───────────┘
└────────────────────┘                │
                                      ▼
┌──────────────────────┐   ┌──────────────────────┐
│  tokenizer-server     │   │  aista-preset-mcp    │
│  :8105,:8080          │   │  :8713               │
│  10.233.2.84          │   │  10.233.7.224        │
└──────────────────────┘   └──────────────────────┘
```

### 4.6 EasyData

```
┌──────────────────┐
│  easydata-mariana │
│  :8290            │
│  10.233.15.232    │
└────────┬─────────┘
         │
         ▼
┌──────────────────┐     ┌──────────────────┐
│  prompt-engine    │     │  airflow-        │
│  :8296            │     │  webserver:8080  │
│  10.233.0.88      │     │  10.233.11.159   │
└──────────────────┘     └──────────────────┘
```

### 4.7 Navi-Guard (导航守卫)

```
┌──────────────────────┐
│  navi-guard           │
│  :8081,:8082          │
│  10.233.14.234        │
│  (统一入口守卫服务)    │
└──────────────────────┘
```

---

## 5. 基础设施层

### 5.1 服务网格 (istio-system)

```
┌──────────────────────────────────────────────────────┐
│                    istiod                             │
│              Service Mesh 控制面                      │
│  ClusterIP 10.233.1.224                              │
│  端口: 15010(plain), 15012(mTLS), 443(webhook),     │
│        15014(monitoring)                             │
└──────────────────────┬───────────────────────────────┘
                       │ istio 协议
                       ▼
┌──────────────────────────────────────────────────────┐
│              istio-ingressgateway                      │
│  LoadBalancer 10.233.7.238 (pending)                  │
│  80:24696/TCP, 443:23188/TCP, 15021:22442/TCP         │
│  15090:28041/TCP (Prometheus 监控)                     │
│  Pod: 10.234.0.13                                     │
└──────────────────────────────────────────────────────┘
```

**注意**: Istio 虽已部署（istiod + ingressgateway），但 Service 注解中未发现明显的 sidecar 注入（istio-proxy），可能在部分服务上未启用。

### 5.2 Ingress 控制器 (ingress-nginx)

```
┌──────────────────────────────────────────────────────┐
│           ingress-nginx-controller                     │
│  ClusterIP: 10.233.14.68                              │
│  端口: 80/TCP, 443/TCP                                │
│  27 个 Ingress 资源的单一入口                           │
│  Pod: 10.36.250.28 (hostNetwork)                      │
│                                                        │
│  ┌─────────────────────────────────────────────────┐  │
│  │  Ingress 路由表 (按 Host 分组)                    │  │
│  │                                                   │  │
│  │  ab3.gzbh-intel023.gzbh.deepy.cn ──→ 25+ 服务    │  │
│  │  aibase-usercenter.* ──→ aibase-user-center       │  │
│  │  iregistry.baidu-int.com ──→ docker-distribution  │  │
│  └─────────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────┘
```

### 5.3 DNS 体系

```
Pod DNS 解析链:
  Pod → node-local-dns:53 (169.254.25.10)
       → coredns (10.233.0.3) [集群内域名]
       → Baidu DNS (10.10.10.10, 10.10.10.20) [外部域名]
```

### 5.4 监控与日志

```
┌──────────────────┐     ┌──────────────────────┐
│  loki-stack       │     │  kube-prometheus-    │
│  :3100            │     │  stack-kubelet       │
│  10.233.13.237    │     │  (headless, 监控指标) │
│  (日志聚合)        │     └──────────────────────┘
└────────┬─────────┘            │
         │                      ▼
         ▼              ┌──────────────────┐
┌──────────────────┐    │  gluster-exporter │
│  aibase-filebeat  │    │  :9713           │
│  (DaemonSet)      │    │  10.233.15.254   │
│  收集 Pod 日志     │    │  (存储监控)       │
└──────────────────┘    └──────────────────┘
```

---

## 6. 数据存储层

### 6.1 关系型数据库

```
┌───────────────────────────────────────────────────────────────┐
│                     PostgreSQL HA                               │
│                                                               │
│  pgpool (代理层) ──→ PostgreSQL Primary ──→ PostgreSQL Standby │
│  NodePort 5432:8432   ClusterIP 5432           headless        │
│  10.233.12.250        10.233.13.160                           │
│  Pod: 10.234.0.190    Pod: 10.234.0.182                       │
└───────────────────────────────────────────────────────────────┘

┌───────────────────────────────────────────────────────────────┐
│                     XDB MySQL                                  │
│                                                               │
│  xdb-mysql-leader ──→ xdbmysql80 (headless, 3306)             │
│  NodePort 8306:8306   Pod: 10.234.0.192                       │
│  10.233.1.201                                                 │
│                                                               │
│  配套: xdbmysql80-xdbzookeeper (2181) - 3 节点 ZooKeeper      │
│        Pods: 10.234.0.113, 10.234.0.37, 10.234.0.193         │
└───────────────────────────────────────────────────────────────┘
```

### 6.2 缓存层

```
┌──────────────────────────────────────────────────────────────┐
│                    Redis Sentinel                              │
│                                                               │
│  redis-sentinel-redis-amd64 ClusterIP 6379,26379              │
│  10.233.0.17                                                  │
│  3 节点: 10.234.0.129, 10.234.0.142, 10.234.0.12             │
└──────────────────────────────────────────────────────────────┘

┌──────────────────────────────────────────────────────────────┐
│                    Redis Cluster                               │
│                                                               │
│  redis-cluster ClusterIP:6379                                 │
│  10.233.2.62                                                  │
│  6 节点: 10.234.0.167, .154, .59, .189, .161, .114           │
└──────────────────────────────────────────────────────────────┘
```

### 6.3 文档存储

```
┌──────────────────────────────────────────────────────────────┐
│                    Elasticsearch 7                             │
│                                                               │
│  elasticsearch-7-master ClusterIP 9200,9300                   │
│  10.233.11.199                                                │
│  3 节点: 10.234.0.144, 10.234.0.143, 10.234.0.181            │
│  Exporter: NodePort 9108:27059                                │
└──────────────────────────────────────────────────────────────┘

┌──────────────────────────────────────────────────────────────┐
│                    MongoDB Sharding                            │
│                                                               │
│  mongodb-sharding ClusterIP 27017                             │
│  10.233.10.149                                                │
│  组件: mongos (路由) + configsvr (配置) + shard0 (分片)       │
└──────────────────────────────────────────────────────────────┘
```

### 6.4 对象存储

```
┌──────────────────────────────────────────────────────────────┐
│                    MinIO (S3 兼容)                              │
│                                                               │
│  minio ClusterIP 9000(API), 9001(Console)                     │
│  10.233.13.69 (tianniu 命名空间)                               │
│  Pod: 10.234.0.31                                             │
│                                                               │
│  外部代理:                                                    │
│  - s3-proxy-server (ai-apaas, ClusterIP 8080)                 │
│  - s3-proxy-server-nginx (ai-apaas, ClusterIP 8080)           │
│  - minio-external-proxy (ExternalName → 外部 MinIO)          │
│  - minio-proxy-test-publicfiles (ai-apaas, ClusterIP 8080)    │
└──────────────────────────────────────────────────────────────┘
```

### 6.5 分布式存储 (GlusterFS)

```
┌──────────────────────────────────────────────────────────────┐
│                    GlusterFS 持久卷                             │
│                                                               │
│  glusterfs-ss-default-storage (default) ClusterIP:1/TCP       │
│  10.233.6.183                                                 │
│                                                               │
│  glusterfs-ss-default-storage (loki-system) ClusterIP:1/TCP   │
│  10.233.5.101                                                 │
│                                                               │
│  5 个 brick 进程 + glusterd(24007) + gluster-exporter(9713)   │
│  CSI Provisioner: csi-provisioner (10.233.12.235)            │
└──────────────────────────────────────────────────────────────┘
```

### 6.6 镜像仓库

```
┌──────────────────────────────────────────────────────────────┐
│                    Docker Distribution                         │
│                                                               │
│  docker-distribution ClusterIP 80,443                         │
│  10.233.0.203 (tianniu)                                       │
│  Ingress: iregistry.baidu-int.com                            │
└──────────────────────────────────────────────────────────────┘
```

---

## 7. 服务间调用关系矩阵

### 7.1 AI 平台 → 数据存储依赖

| 上游服务 | 下游依赖 | 依赖类型 |
|---------|---------|---------|
| aibase-backend | PostgreSQL (pgpool) | 关系型数据库 |
| aibase-backend | Redis Sentinel | 缓存 |
| aibase-backend | XDB MySQL | 关系型数据库 |
| aibase-user-center | PostgreSQL (pgpool) | 用户数据 |
| aibase-user-center | Redis Sentinel | 会话缓存 |
| aibase-idaas | idaas-hestia | 身份管理 |
| aibase-idaas | PostgreSQL (pgpool) | 身份数据 |
| copilot-engine-api | Redis | LLM 响应缓存 |
| copilot-engine-api | xma-embedding-reranker | 语义检索 |
| copilot-engine-api | memory-service | 会话记忆 |
| copilot-engine-worker | PostgreSQL (pgpool) | 任务持久化 |
| bml-scheduler | XDB MySQL | 调度元数据 |
| bml-scheduler | bml-unified-storage | 存储 |
| bml-image | docker-distribution | 镜像仓库 |
| bml-object-server | MinIO / S3 Proxy | 对象存储 |
| elasticsearch | GlusterFS | 索引数据持久化 |
| loki-stack | GlusterFS | 日志数据持久化 |
| airflow-webserver | PostgreSQL (pgpool) | 工作流元数据 |
| mongodb-sharding | GlusterFS | 分片数据持久化 |
| postgresql | GlusterFS | 数据库持久化 |
| xdbmysql80 | GlusterFS (?) | MySQL 持久化 |

### 7.2 服务网格代理关系

```
┌────────────────────────────────────────────────────────────┐
│  Istio 服务网格 (部分启用)                                   │
│                                                            │
│  istiod ──→ 管理 {{.Namespace}} 中的 sidecar 代理          │
│  istio-ingressgateway ──→ 路由到启用了 sidecar 的服务       │
│                                                            │
│  当前状态: 已部署但多数服务无 sidecar 注入                   │
└────────────────────────────────────────────────────────────┘

┌────────────────────────────────────────────────────────────┐
│  nginx (宿主机) → Ingress Controller 路由                   │
│                                                            │
│  宿主机 nginx:80/443 ──→ ingress-nginx-controller:80/443  │
│       │                                                    │
│       ├──→ ai-apaas 服务 (Copilot/RAG/Workflow 等)         │
│       ├──→ default 服务 (AI Base/BML/Qianfan 等)           │
│       ├──→ istio-ingressgateway (部分服务)                  │
│       └──→ loki-stack (日志查询)                           │
└────────────────────────────────────────────────────────────┘
```

### 7.3 集群内基础依赖

| 消费者 | 生产者 | 用途 |
|-------|--------|------|
| 所有 Pod | coredns (10.233.0.3) | DNS 服务发现 |
| 所有 Pod | node-local-dns (169.254.25.10) | DNS 缓存 |
| 所有 Pod | kubernetes API (10.233.0.1:443) | API 访问 |
| 所有 Service | kube-proxy | 网络代理 |
| 部分 Pod | istiod (10.233.1.224) | Istio 控制面 |
| 存储消费者 | csi-provisioner (10.233.12.235) | 动态卷供给 |
| 集群 | glusterfs-ss-default-storage | 分布式存储 |

---

## 8. 命名空间全景

```
kube-system ──────────────────────────────────────────────┐
│ coredns, kube-dns-upstream, node-local-dns             │
│ kube-prometheus-stack-kubelet, kube-proxy              │
│ nginx-proxy, aibase-filebeat                           │
│ fuse-device-plugin, nvidia-device-plugin               │
└────────────────────────────────────────────────────────┘

ingress-nginx ───────────────────────────────────────────┐
│ ingress-nginx-controller                               │
└────────────────────────────────────────────────────────┘

istio-system ────────────────────────────────────────────┐
│ istiod, istio-ingressgateway                           │
└────────────────────────────────────────────────────────┘

ai-apaas (~35 services) ─────────────────────────────────┐
│ ★ Copilot 引擎: web, api, worker, memory, RAG 队列     │
│ ★ AGI Dev Platform: api, beat-worker, workers          │
│ ★ MCP: mcp-service, mcp-executor, sandbox              │
│ ★ Doc Search: doc-search-api, doc-search-worker        │
│ ★ AppBuilder: appbuilder-fe, appbuilder-docs-fe, Ray   │
│ ★ Workflow: workflow-api, workflow-worker              │
│ ★ 基础: db-search, db-ui, file-server, jobmanager     │
│ ★ 代码: code-manager, code-runner                      │
│ ★ 存储: s3-proxy-server, publicfiles                   │
└────────────────────────────────────────────────────────┘

default (~48 services) ──────────────────────────────────┐
│ ★ AI Base: fe, backend, console-hub, authorization     │
│ ★ BML: scheduler, image, object-server, resource, etc  │
│ ★ IDaaS: idaas-nginx, idaas-hestia                     │
│ ★ Qianfan: qianfan-pro-fe, qianfan-pro-fe-lite         │
│ ★ AI Station: server, etcd, tokenizer, preset-mcp      │
│ ★ EasyData: mariana, prompt-engine, airflow            │
│ ★ 数据库: PostgreSQL HA, XDB MySQL, ES, MongoDB, Redis │
│ ★ 其他: navi-guard, cluster-agent, storage-fe         │
└────────────────────────────────────────────────────────┘

tianniu ─────────────────────────────────────────────────┐
│ docker-distribution, minio                             │
└────────────────────────────────────────────────────────┘

loki-system ─────────────────────────────────────────────┐
│ loki-stack, loki-stack-promtail, glusterfs-storage     │
└────────────────────────────────────────────────────────┘

redis-cluster ───────────────────────────────────────────┐
│ redis-cluster (6 nodes)                                │
└────────────────────────────────────────────────────────┘

volcano-system ──────────────────────────────────────────┐
│ volcano-admission, volcano-scheduler, volcano-controller│
└────────────────────────────────────────────────────────┘

其他 ────────────────────────────────────────────────────┐
│ kubeflow: training-operator                            │
│ paddle-system: paddle-controller                       │
│ paddleflow: paddleflow-server                          │
│ ai-base: four-layer-proxy                              │
│ ai-sso: braum                                          │
│ aista-default: station-ais-mcpserver-xcsg-m0(-m0)      │
└────────────────────────────────────────────────────────┘
```

### 命名空间流量矩阵

| ↓发起方 / 接收方→ | ai-apaas | default | istio | kube-system | tianniu | redis-cluster |
|-----------------|---------|---------|-------|-------------|---------|--------------|
| ai-apaas | ✔ 内部调用 | ✔ DB/认证/存储 | ✘ | ✔ DNS | ✔ MinIO | ✔ Redis |
| default | ✔ (部分) | ✔ 内部调用 | ✘ | ✔ DNS | ✔ Registry | ✔ Redis |
| istio | ✔ 路由 | ✔ 路由 | ✔ 内部 | ✔ DNS | ✘ | ✘ |
| kube-system | ✘ | ✘ | ✘ | ✔ 内部 | ✘ | ✘ |
| loki-system | ✘ | ✘ | ✘ | ✔ DNS/Loki | ✘ | ✘ |

---

## 9. 关键数据流

### 9.1 完整请求链路 (Copilot 对话)

```
外部用户
  │
  ├─ HTTPS ──→ nginx:443 (宿主机)
  │                │
  │                └─→ ingress-nginx-controller (10.233.14.68)
  │                        │
  │                        └─→ copilot-engine-web (10.233.15.62:3300) [NodePort 8186]
  │                                │
  │                                └─→ copilot-engine-api (10.233.4.57:8080)
  │                                        │
  │                                        ├─→ xma-embedding-reranker (10.233.7.185:8080)
  │                                        │       [语义检索 + 重排序]
  │                                        │
  │                                        ├─→ xma-proxy (10.233.0.133:8080)
  │                                        │       [LLM 代理, 转发到外部 LLM API]
  │                                        │
  │                                        ├─→ memory-service (10.233.11.168:8081)
  │                                        │       [会话记忆管理]
  │                                        │
  │                                        ├─→ rag-task-llm-queue-worker
  │                                        │       [RAG LLM 队列处理]
  │                                        │
  │                                        └─→ PostgreSQL (pgpool:5432)
  │                                                [持久化查询历史]
  │
  └─ 数据存储依赖
         │
         ├─→ Redis Sentinel (10.233.0.17:6379) [缓存]
         ├─→ Elasticsearch (10.233.11.199:9200) [知识库索引]
         ├─→ MinIO (10.233.13.69:9000) [文档存储]
         └─→ GlusterFS [持久卷]
```

### 9.2 完整请求链路 (AI Base 管理)

```
外部用户
  │
  ├─ HTTPS ──→ nginx:443
  │                │
  │                └─→ ingress-nginx-controller
  │                        │
  │                        └─→ aibase-fe (10.233.9.175:8082)
  │                                │
  │                                └─→ aibase-backend (10.233.0.243:8101)
  │                                        │
  │                                        ├─→ aibase-authorization-server
  │                                        │       (10.233.0.2:8281) [认证]
  │                                        │
  │                                        ├─→ aibase-user-center
  │                                        │       (10.233.4.176:8082) [用户管理]
  │                                        │       └─→ aibase-idaas
  │                                        │               (10.233.11.58:8667) [统一身份]
  │                                        │
  │                                        ├─→ aibase-console-hub
  │                                        │       (10.233.11.156:8081) [控制台]
  │                                        │
  │                                        ├─→ PostgreSQL (pgpool:5432)
  │                                        ├─→ Redis (10.233.0.17:6379)
  │                                        └─→ XDB MySQL (10.233.1.201:8306)
  │
  └─ BML 子链路
         │
         └─→ bml-scheduler (10.233.6.247:8234)
                 │
                 ├─→ bml-image (10.233.14.218:8086)
                 │       └─→ docker-distribution (iregistry)
                 │
                 ├─→ bml-object-server (10.233.1.226:8868)
                 │       └─→ MinIO / S3 Proxy
                 │
                 ├─→ bml-resource (10.233.7.104:8448)
                 │
                 ├─→ bml-unified-storage (10.233.6.214:8813)
                 │
                 └─→ XDB MySQL
```

### 9.3 存储数据流

```
┌──────────────────────────────────────────────────────┐
│                  存储整体架构                          │
│                                                      │
│  分布式存储: GlusterFS (本地 SSD, 单节点)             │
│       ├── CSI Provisioner ──→ PVC ──→ Pod Mount      │
│       ├── Elasticsearch 数据                          │
│       ├── Loki 日志数据                               │
│       ├── PostgreSQL 数据                             │
│       └── MongoDB 数据                                │
│                                                      │
│  对象存储: MinIO (本地)                               │
│       ├── BML 镜像/模型存储                           │
│       ├── S3 Proxy ──→ 外部 MinIO 网关               │
│       └── 文档附件存储                                │
│                                                      │
│  本地存储: Local Path Provisioner                     │
│       └── 不需要共享的 Pod 临时数据                    │
└──────────────────────────────────────────────────────┘
```

---

## 10. 异常服务清单

以下服务存在异常（非 Running 状态），需要关注：

| 命名空间 | Pod | 状态 | 重启次数 | 可能原因 |
|---------|-----|------|---------|---------|
| ai-apaas | agi-dev-platform-default-worker | CrashLoopBackOff | 26,693 | 代码/配置错误 |
| ai-apaas | agi-dev-platform-draft-export-worker | CrashLoopBackOff | 26,700 | 代码/配置错误 |
| ai-apaas | agi-dev-platform-high-latency-worker | CrashLoopBackOff | 11,215 | 代码/配置错误 |
| ai-apaas | agi-dev-platform-import-worker | CrashLoopBackOff | 26,768 | 代码/配置错误 |
| ai-apaas | agi-dev-platform-template-analyze-worker | CrashLoopBackOff | 26,602 | 代码/配置错误 |
| ai-apaas | memory-service | CrashLoopBackOff | 11,527 | 内存/依赖问题 |
| default | ai-station-load-case-init | CrashLoopBackOff | 11,492 | 初始化失败 |
| default | easydata-mariana-ct-scheduler (x3) | Error | - | 调度任务异常 |
| aista-default | img-1egxe0dmu4iektgc | Error | - | 镜像拉取/启动失败 |
| kube-system | nvidia-device-plugin-daemonset | Running | 15,974 | 异常重启频繁 |

**重点关注**:
1. **AGI Dev Platform 5 个 worker 全部 CrashLoopBackOff** — 可能影响智能体开发功能
2. **memory-service CrashLoopBackOff** — 可能影响 Copilot 会话记忆功能
3. **nvidia-device-plugin 重启 15,974 次** — GPU 插件不稳定，可能影响 GPU 推理服务

---

## 附录 A: 集群关键指标

| 指标 | 值 |
|------|-----|
| 节点数 | 1 (单节点) |
| 命名空间数 | ~14 |
| Service 总数 | ~107 |
| Pod 总数 | ~170 (含已完成 Job) |
| Running Pods | ~120 |
| 异常 Pods | ~10 (CrashLoopBackOff/Error) |
| Ingress 总数 | 27 |
| 存储后端 | GlusterFS + MinIO + Local Path |
| 运行时长 | 190 天 |

## 附录 B: NodePort 端口映射

| NodePort | 目标 Service | 命名空间 |
|---------|-------------|---------|
| 8017 | yf-lite (8124) | ai-apaas |
| 8081 | next-gen-dte (8080) | ai-apaas |
| 8084 | memory-service (8081) | ai-apaas |
| 8186 | copilot-engine-web (3300) | ai-apaas |
| 8265 | ray-cluster-head (8265) | ai-apaas |
| 8306 | xdb-mysql-leader (8306) | default |
| 8432 | pgpool-ha (5432) | default |
| 8583 | airflow-webserver (8080) | default |
| 8590 | jobmanager (5890) | ai-apaas |
| 8667 | aibase-idaas (8667) | default |
| 8681 | aibase-user-center (8082) | default |
| 8710 | db-ui (8301) | ai-apaas |
| 8868 | bml-object-server (8868) | default |
| 8882 | qianfan-autotesting (8082) | default |
| 8899 | qianfan-autotesting (80) | default |
| 8902 | agi-dev-platform-api (5001) | ai-apaas |
| 8949 | braum (8949) | ai-sso |
| 22442 | istio-ingressgateway (15021) | istio-system |
| 23188 | istio-ingressgateway (443) | istio-system |
| 24696 | istio-ingressgateway (80) | istio-system |
| 28041 | istio-ingressgateway (15090) | istio-system |
| 27059 | elasticsearch-exporter (9108) | default |
| 32767 | four-layer-proxy (80) | ai-base |

---

*本文档基于 2026-05-07 实时数据，通过 CDP Relay 方案远程采集 `kubectl` 输出生成。*