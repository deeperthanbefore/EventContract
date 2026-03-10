#!/bin/bash

# Frontend Docker 测试脚本
# 用法：
#   ./test-docker.sh                    # 运行所有测试
#   ./test-docker.sh <test-file>        # 运行指定测试文件
#   ./test-docker.sh --ui               # 启动测试 UI（需要端口映射）

set -e

# 颜色输出
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

echo -e "${GREEN}========================================${NC}"
echo -e "${GREEN}Frontend Docker 测试${NC}"
echo -e "${GREEN}========================================${NC}"

# 检查是否需要构建镜像
if [ "$1" = "--build" ]; then
    echo -e "${YELLOW}构建测试镜像...${NC}"
    docker compose build frontend-test
    shift
fi

# 根据参数决定运行命令
if [ "$1" = "--ui" ]; then
    echo -e "${YELLOW}启动测试 UI...${NC}"
    echo -e "${YELLOW}访问 http://localhost:51204/__vitest__/${NC}"
    docker compose run --rm -p 51204:51204 frontend-test npm run test:ui -- --host 0.0.0.0
elif [ -n "$1" ]; then
    echo -e "${YELLOW}运行测试文件: $1${NC}"
    docker compose run --rm frontend-test npm run test:run -- "$1"
else
    echo -e "${YELLOW}运行所有测试...${NC}"
    docker compose run --rm frontend-test npm run test:run
fi

echo -e "${GREEN}========================================${NC}"
echo -e "${GREEN}测试完成！${NC}"
echo -e "${GREEN}========================================${NC}"
