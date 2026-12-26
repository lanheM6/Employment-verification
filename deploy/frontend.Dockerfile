# ============================================================
# 前端镜像构建文件
# 作用：把前端静态页面 + Nginx 配置，打包成一个容器。
# Nginx 在这里身兼两职：① 托管静态页面  ② 把 /api 请求转发给后端。
# ============================================================

# nginx:alpine —— 官方 Nginx 镜像，"alpine" 是超轻量的 Linux 发行版，体积小。
FROM nginx:alpine

# 用我们自己的配置覆盖 Nginx 默认配置。
# 注意：这个 COPY 的路径是"相对构建上下文（仓库根目录）"的，
# 因为 docker-compose 里把 context 设成了仓库根目录（见 deploy/docker-compose.yml）。
COPY deploy/nginx.conf /etc/nginx/conf.d/default.conf

# 把前端静态文件拷到 Nginx 默认的网页根目录。
COPY src/frontend /usr/share/nginx/html

# 前端是纯静态文件，没有自己的启动命令；
# Nginx 镜像自带 CMD（前台运行 nginx），所以我们不用写 CMD。
