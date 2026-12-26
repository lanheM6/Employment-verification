# ============================================================
# 后端镜像构建文件（Dockerfile）
# 作用：把后端代码 + Python 运行环境，打包成一个"集装箱"。
# 任何装了 Docker 的机器，都能用这个文件构建出一模一样的运行环境。
# ============================================================

# FROM：基于一个现成的基础镜像。python:3.11-slim 是官方提供的
# "精简版 Python 3.11 环境"（slim = 去掉文档等不必要文件，体积小）。
FROM python:3.11-slim

# WORKDIR：设定容器内的"工作目录"。之后的命令都在这个目录下执行，
# 相当于先 cd /app。目录不存在会自动创建。
WORKDIR /app

# COPY：把本机文件拷进镜像。
# 注意这里"只拷贝 requirements.txt，先装依赖"是有讲究的——
# Docker 会为每条命令生成一层"缓存"，只要 requirements.txt 内容没变，
# 下面这条 pip install 就会直接命中缓存，不用重新下载依赖。
# 如果一股脑 COPY . 把代码也拷进来，代码一改缓存就失效，构建会慢很多。
COPY requirements.txt .

# RUN：在"构建镜像"这个阶段执行命令。这里执行 pip 安装。
#   --no-cache-dir   不保留下载缓存，减小镜像体积
#   -i 阿里云源      国内服务器装依赖更快（海外服务器可去掉这一行）
RUN pip install --no-cache-dir -r requirements.txt \
    -i https://mirrors.aliyun.com/pypi/simple/

# 依赖装好后，才拷贝业务代码（代码经常变，放在靠后的层，改动时代价最小）
COPY main.py audit.py ./

# 建一个目录用来挂载数据库文件（真正的数据在运行时通过数据卷挂进来，
# 这里只是先占个位置，让路径语义更清晰）
RUN mkdir -p /data

# EXPOSE：声明"这个容器打算监听哪个端口"。
# 注意：它只是给人看的"文档"，并不会真的开放端口；
# 真正决定端口如何映射的是 docker run -p 或 docker-compose 的 ports。
EXPOSE 8000

# CMD：容器启动时执行的命令（区别于 RUN，CMD 在"运行时"而非"构建时"）。
#   --host 0.0.0.0  监听容器内的所有网卡。默认 127.0.0.1 会让外面的 Nginx 连不进来。
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
