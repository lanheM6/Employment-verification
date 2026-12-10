"""
剪贴板监听器 - 企业信息自动收集器
===================================
本模块包含核心的 ClipboardMonitor 类，负责监听剪贴板变化、
过滤企业信息、去重、格式化并保存到文件。
"""

import hashlib
import logging
import os
import re
import time
from datetime import datetime
from typing import Optional, Set

import pyperclip

import config


class ClipboardMonitor:
    """
    剪贴板监听器类
    
    持续监控剪贴板内容变化，当检测到包含企业信息的文本时，
    自动将其格式化并追加保存到指定的TXT文件中。
    
    主要功能：
    - 实时监听剪贴板变化
    - 智能识别企业信息内容
    - 内容去重，避免重复保存
    - 格式化输出，添加时间戳和元数据
    - 自动提取企业名称
    
    使用示例：
        monitor = ClipboardMonitor()
        monitor.run()
    """

    def __init__(self, output_filepath: Optional[str] = None):
        """
        初始化剪贴板监听器
        
        Args:
            output_filepath: 输出文件路径，如果为None则使用配置文件中的默认路径
        """
        # 配置日志系统
        self._setup_logging()

        # 设置输出文件路径
        self.output_filepath = output_filepath or config.OUTPUT_FILEPATH

        # 保存上次剪贴板内容，用于检测变化
        self._last_content: str = ""

        # 历史内容哈希集合，用于去重判断
        self._content_hashes: Set[str] = set()

        # 已保存的记录数量（用于生成唯一编号）
        self._record_count: int = 0

        # 程序启动时间
        self._start_time: datetime = datetime.now()

        # 初始化输出文件
        self._init_output_file()

        # 加载已有记录的哈希值（用于程序重启后继续去重）
        self._load_existing_hashes()

        self.logger.info("剪贴板监听器初始化完成")
        self.logger.info(f"输出文件: {os.path.abspath(self.output_filepath)}")

    def _setup_logging(self) -> None:
        """配置日志系统"""
        self.logger = logging.getLogger("ClipboardMonitor")
        self.logger.setLevel(getattr(logging, config.LOG_LEVEL, logging.INFO))

        # 避免重复添加处理器
        if not self.logger.handlers:
            handler = logging.StreamHandler()
            handler.setLevel(getattr(logging, config.LOG_LEVEL, logging.INFO))
            formatter = logging.Formatter(config.LOG_FORMAT, config.LOG_DATE_FORMAT)
            handler.setFormatter(formatter)
            self.logger.addHandler(handler)

    def _init_output_file(self) -> None:
        """
        初始化输出文件
        
        如果文件不存在，则创建文件并写入文件头信息；
        如果文件已存在，则读取已有记录数量。
        """
        try:
            # 确保输出目录存在（默认配置为项目内的 output/ 目录）
            output_dir = os.path.dirname(os.path.abspath(self.output_filepath))
            if output_dir:
                os.makedirs(output_dir, exist_ok=True)

            if not os.path.exists(self.output_filepath):
                # 文件不存在，创建新文件并写入头部
                with open(self.output_filepath, "w", encoding="utf-8") as f:
                    header = (
                        f"{'=' * config.SEPARATOR_LENGTH}\n"
                        f"  企业信息收集记录\n"
                        f"{'=' * config.SEPARATOR_LENGTH}\n"
                        f"创建时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
                        f"{'=' * config.SEPARATOR_LENGTH}\n\n"
                    )
                    f.write(header)
                self.logger.info("已创建新的输出文件")
            else:
                # 文件已存在，统计已有记录数量
                self._count_existing_records()
                self.logger.info(f"输出文件已存在，当前已有 {self._record_count} 条记录")

        except PermissionError:
            self.logger.error(f"无法写入文件 '{self.output_filepath}'，请检查文件权限")
            raise
        except OSError as e:
            self.logger.error(f"创建输出文件时发生错误: {e}")
            raise

    def _count_existing_records(self) -> None:
        """统计输出文件中已有的记录数量"""
        try:
            with open(self.output_filepath, "r", encoding="utf-8") as f:
                content = f.read()
                # 通过匹配 "企业 #数字" 格式来统计记录数
                matches = re.findall(r"企业 #(\d+)", content)
                if matches:
                    self._record_count = max(int(m) for m in matches)
        except (OSError, ValueError) as e:
            self.logger.warning(f"统计已有记录时出错: {e}，将从0开始计数")
            self._record_count = 0

    def _load_existing_hashes(self) -> None:
        """
        加载已有记录的内容哈希值
        
        读取输出文件中已保存的所有企业信息，计算其哈希值并存入集合，
        以便程序重启后仍能进行去重判断。
        """
        if not config.ENABLE_DEDUPLICATION:
            return

        try:
            if not os.path.exists(self.output_filepath):
                return

            with open(self.output_filepath, "r", encoding="utf-8") as f:
                content = f.read()

            # 提取已有记录的社会信用代码或企业名称用于去重
            # 优先用信用代码（唯一标识），没有则用企业名称
            credit_codes = re.findall(r"社会信用代码: (.+)", content)
            for code in credit_codes:
                code = code.strip()
                if code and code != "未获取":
                    content_hash = self._compute_hash(code)
                    if content_hash:
                        self._content_hashes.add(content_hash)

            # 补充：用企业名称去重（兼容旧格式记录）
            names = re.findall(r"企业名称: (.+)", content)
            for name in names:
                name = name.strip()
                if name and name != "未知企业":
                    content_hash = self._compute_hash(name)
                    if content_hash:
                        self._content_hashes.add(content_hash)

            if self._content_hashes:
                self.logger.info(f"已加载 {len(self._content_hashes)} 条历史记录的哈希值")

        except OSError as e:
            self.logger.warning(f"加载历史哈希值时出错: {e}")

    @staticmethod
    def _compute_hash(content: str) -> str:
        """
        计算内容的哈希值，用于去重判断
        
        Args:
            content: 待计算哈希的文本内容
            
        Returns:
            内容的哈希值字符串
        """
        # 移除所有空白字符后计算哈希，确保格式差异不影响去重
        normalized = re.sub(r"\s+", "", content)
        if not normalized:
            return ""

        if config.HASH_ALGORITHM == "sha256":
            return hashlib.sha256(normalized.encode("utf-8")).hexdigest()
        else:
            # 默认使用 md5
            return hashlib.md5(normalized.encode("utf-8")).hexdigest()

    def is_valid_content(self, content: str) -> bool:
        """
        判断剪贴板内容是否为有效的企业信息
        
        判断逻辑：
        1. 内容长度必须超过最小长度阈值
        2. 内容中必须包含足够数量的企业信息关键词
        
        Args:
            content: 待判断的文本内容
            
        Returns:
            True 表示是有效的企业信息，False 表示不是
        """
        # 检查内容长度
        if len(content.strip()) < config.MIN_CONTENT_LENGTH:
            self.logger.debug(f"内容长度不足 ({len(content.strip())} < {config.MIN_CONTENT_LENGTH})，已忽略")
            return False

        # 统计匹配的关键词数量
        matched_keywords = []
        for keyword in config.ENTERPRISE_KEYWORDS:
            if keyword in content:
                matched_keywords.append(keyword)

        match_count = len(matched_keywords)

        if match_count < config.MIN_KEYWORD_MATCHES:
            self.logger.debug(
                f"关键词匹配不足 ({match_count}/{config.MIN_KEYWORD_MATCHES})，"
                f"匹配到的关键词: {matched_keywords}，已忽略"
            )
            return False

        self.logger.debug(f"关键词匹配通过 ({match_count}个): {matched_keywords}")
        return True

    def is_duplicate(self, content: str) -> bool:
        """
        判断内容是否为重复记录

        以统一社会信用代码或企业名称作为去重依据，
        同一企业不会重复保存。

        Args:
            content: 待判断的文本内容

        Returns:
            True 表示内容重复，False 表示不重复
        """
        if not config.ENABLE_DEDUPLICATION:
            return False

        cleaned = self.clean_content(content)
        credit_code = self._extract_social_credit_code(cleaned)
        dedup_key = credit_code if credit_code != "未获取" else self.extract_company_name(cleaned)

        content_hash = self._compute_hash(dedup_key)

        if not content_hash:
            return False

        if content_hash in self._content_hashes:
            self.logger.info("检测到重复内容，已跳过")
            return True

        return False

    def clean_content(self, content: str) -> str:
        """
        清理内容，移除多余空行和空白字符
        
        清理规则：
        1. 移除每行首尾空白（可配置）
        2. 将连续的多个空行压缩为指定数量的空行
        3. 移除内容首尾的空白行
        
        Args:
            content: 待清理的文本内容
            
        Returns:
            清理后的文本内容
        """
        if not config.ENABLE_CONTENT_CLEANUP:
            return content

        lines = content.split("\n")

        # 处理每一行
        processed_lines = []
        if config.STRIP_LINES:
            processed_lines = [line.strip() for line in lines]
        else:
            processed_lines = lines

        # 压缩连续空行
        result_lines = []
        empty_count = 0
        for line in processed_lines:
            if line == "":
                empty_count += 1
                if empty_count <= config.MAX_CONSECUTIVE_EMPTY_LINES:
                    result_lines.append(line)
            else:
                empty_count = 0
                result_lines.append(line)

        # 移除首尾空行
        while result_lines and result_lines[0] == "":
            result_lines.pop(0)
        while result_lines and result_lines[-1] == "":
            result_lines.pop()

        return "\n".join(result_lines)

    def extract_company_name(self, content: str) -> str:
        """
        尝试从内容中提取公司名称
        
        提取策略（按优先级）：
        1. 匹配 "公司名称：XXX" 或 "公司名称:XXX" 格式
        2. 匹配 "名称：XXX公司" 格式
        3. 匹配包含公司类型后缀的行（如"有限公司"、"股份公司"等）
        4. 如果以上均未匹配到，返回"未知企业"
        
        Args:
            content: 待提取的文本内容
            
        Returns:
            提取到的公司名称，未找到则返回"未知企业"
        """
        # 策略1：匹配 "企业名称：XXX" 格式
        pattern0 = r"企业名称[：:]\s*(.+)"
        match = re.search(pattern0, content)
        if match:
            name = match.group(1).strip()
            if name:
                return name

        # 策略2：匹配 "公司名称：XXX" 格式
        pattern1 = r"公司名称[：:]\s*(.+)"
        match = re.search(pattern1, content)
        if match:
            name = match.group(1).strip()
            if name:
                return name

        # 策略2：匹配 "名称：XXX公司" 格式
        pattern2 = r"名\s*称[：:]\s*(.+?公司)"
        match = re.search(pattern2, content)
        if match:
            name = match.group(1).strip()
            if name:
                return name

        # 策略3：匹配包含公司类型后缀的行
        company_suffixes = [
            "有限责任公司",
            "有限公司",
            "股份有限公司",
            "股份公司",
            "集团有限公司",
            "集团公司",
            "合伙企业",
            "有限合伙",
            "无限公司",
        ]
        # 按长度降序排列，优先匹配更具体的后缀
        company_suffixes.sort(key=len, reverse=True)

        for line in content.split("\n"):
            line = line.strip()
            for suffix in company_suffixes:
                if suffix in line:
                    # 尝试提取完整的公司名称
                    # 匹配中文字符、英文字母、数字、括号等常见公司名称字符
                    name_pattern = r"[\u4e00-\u9fa5A-Za-z0-9（）()\-\s]+" + re.escape(suffix)
                    name_match = re.search(name_pattern, line)
                    if name_match:
                        name = name_match.group(0).strip()
                        # 清理名称中可能包含的前缀标点
                        name = re.sub(r"^[：:，,\s]+", "", name)
                        if len(name) > 2:  # 名称至少3个字符
                            return name

        # 策略4：匹配 "企业：XXX" 格式
        pattern4 = r"企业[名称]*[：:]\s*(.+)"
        match = re.search(pattern4, content)
        if match:
            name = match.group(1).strip()
            if name:
                return name

        return "未知企业"

    def _extract_social_credit_code(self, content: str) -> str:
        """
        从内容中提取统一社会信用代码

        Args:
            content: 文本内容

        Returns:
            统一社会信用代码，未找到则返回"未获取"
        """
        # 匹配 "统一社会信用代码：18位代码" 格式
        pattern = r"统一社会信用代码[：:]\s*([A-Za-z0-9]+)"
        match = re.search(pattern, content)
        if match:
            return match.group(1).strip()
        # 匹配 "社会信用代码：18位代码" 格式
        pattern2 = r"社会信用代码[：:]\s*([A-Za-z0-9]+)"
        match = re.search(pattern2, content)
        if match:
            return match.group(1).strip()
        return "未获取"

    def _extract_registered_capital(self, content: str) -> str:
        """
        从内容中提取注册资本

        Args:
            content: 文本内容

        Returns:
            注册资本字符串，未找到则返回"未获取"
        """
        pattern = r"注册资本[：:]\s*(.+)"
        match = re.search(pattern, content)
        if match:
            return match.group(1).strip()
        return "未获取"

    def save_to_file(self, content: str, source_info: str = "手动复制") -> bool:
        """
        将企业信息追加保存到输出文件

        保存格式仅包含三个字段：
        - 企业名称
        - 社会信用代码
        - 注册资本

        Args:
            content: 待保存的企业信息内容
            source_info: 保留参数，不再写入文件

        Returns:
            True 表示保存成功，False 表示保存失败
        """
        try:
            # 清理内容
            cleaned_content = self.clean_content(content)

            # 提取信息
            company_name = self.extract_company_name(cleaned_content)
            credit_code = self._extract_social_credit_code(cleaned_content)
            capital = self._extract_registered_capital(cleaned_content)

            # 递增记录编号
            self._record_count += 1
            record_number = self._record_count

            # 构建格式化的记录块（仅包含三个字段）
            separator = config.SEPARATOR_CHAR * config.SEPARATOR_LENGTH
            record_block = (
                f"{separator}\n"
                f"企业 #{record_number:03d}\n"
                f"企业名称: {company_name}\n"
                f"社会信用代码: {credit_code}\n"
                f"注册资本: {capital}\n"
                f"{separator}\n\n"
            )

            # 追加写入文件
            with open(self.output_filepath, "a", encoding="utf-8") as f:
                f.write(record_block)

            # 以信用代码（或企业名称）作为去重依据
            if config.ENABLE_DEDUPLICATION:
                dedup_key = credit_code if credit_code != "未获取" else company_name
                content_hash = self._compute_hash(dedup_key)
                if content_hash:
                    self._content_hashes.add(content_hash)

            # 输出保存确认信息
            self.logger.info(
                f"已保存: 企业 #{record_number:03d} | "
                f"名称: {company_name} | "
                f"信用代码: {credit_code}"
            )

            # Windows 下播放提示音
            if config.PLAY_SOUND_ON_SAVE:
                try:
                    import winsound
                    winsound.Beep(800, 200)
                except (ImportError, RuntimeError):
                    pass

            return True

        except PermissionError:
            self.logger.error(f"无法写入文件 '{self.output_filepath}'，请检查文件是否被其他程序占用")
            return False
        except OSError as e:
            self.logger.error(f"保存文件时发生错误: {e}")
            return False

    def _check_clipboard(self) -> Optional[str]:
        """
        检查剪贴板内容是否发生变化
        
        Returns:
            如果剪贴板有新的文本内容则返回该内容，否则返回None
        """
        try:
            current_content = pyperclip.paste()
        except pyperclip.PyperclipException as e:
            self.logger.warning(f"无法访问剪贴板: {e}")
            return None
        except Exception as e:
            self.logger.warning(f"读取剪贴板时发生未知错误: {e}")
            return None

        # 检查内容是否发生变化
        if current_content == self._last_content:
            return None

        # 检查是否为文本内容（排除图片等非文本内容）
        if not isinstance(current_content, str) or not current_content.strip():
            return None

        # 更新上次内容记录
        self._last_content = current_content

        return current_content

    def _process_content(self, content: str) -> None:
        """
        处理检测到的新剪贴板内容
        
        处理流程：
        1. 验证内容是否为企业信息
        2. 检查内容是否重复
        3. 保存到文件
        
        Args:
            content: 新检测到的剪贴板内容
        """
        # 验证是否为企业信息
        if not self.is_valid_content(content):
            self.logger.debug("内容不符合企业信息特征，已忽略")
            return

        # 检查是否重复
        if self.is_duplicate(content):
            return

        # 保存到文件
        success = self.save_to_file(content)
        if not success:
            self.logger.error("保存企业信息失败")

    def get_statistics(self) -> dict:
        """
        获取运行统计信息
        
        Returns:
            包含统计信息的字典，包括：
            - record_count: 已保存的记录数量
            - hash_count: 去重哈希集合大小
            - run_duration: 运行时长（秒）
            - output_file: 输出文件路径
        """
        duration = (datetime.now() - self._start_time).total_seconds()
        hours = int(duration // 3600)
        minutes = int((duration % 3600) // 60)
        seconds = int(duration % 60)

        return {
            "record_count": self._record_count,
            "hash_count": len(self._content_hashes),
            "run_duration": f"{hours:02d}:{minutes:02d}:{seconds:02d}",
            "run_seconds": duration,
            "output_file": os.path.abspath(self.output_filepath),
        }

    def print_statistics(self) -> None:
        """打印运行统计信息到控制台"""
        stats = self.get_statistics()
        separator = config.SEPARATOR_CHAR * config.SEPARATOR_LENGTH

        print(f"\n{separator}")
        print("  运行统计")
        print(separator)
        print(f"  已保存记录数: {stats['record_count']}")
        print(f"  去重哈希数量: {stats['hash_count']}")
        print(f"  运行时长: {stats['run_duration']}")
        print(f"  输出文件: {stats['output_file']}")
        print(separator)

    def run(self) -> None:
        """
        启动剪贴板监听主循环
        
        持续监听剪贴板变化，当检测到新的企业信息内容时自动保存。
        该方法会阻塞当前线程，直到用户按下 Ctrl+C 终止程序。
        
        主循环流程：
        1. 检查剪贴板内容是否变化
        2. 如果有新内容，进行验证和处理
        3. 等待指定的检查间隔
        4. 重复步骤1-3
        """
        self.logger.info("开始监听剪贴板...")
        self.logger.info("请在浏览器中打开企业信息页面，复制内容即可自动保存")
        self.logger.info("按 Ctrl+C 终止程序\n")

        try:
            # 初始化上次内容为当前剪贴板内容，避免启动时误保存
            try:
                self._last_content = pyperclip.paste() or ""
            except Exception:
                self._last_content = ""

            while True:
                # 检查剪贴板
                new_content = self._check_clipboard()

                if new_content is not None:
                    # 检测到新内容，进行处理
                    self._process_content(new_content)

                # 等待下一次检查
                time.sleep(config.CLIPBOARD_CHECK_INTERVAL)

        except KeyboardInterrupt:
            # 用户按下 Ctrl+C，优雅退出
            self.logger.info("\n收到终止信号，正在退出...")
            self.print_statistics()
            self.logger.info("程序已退出")
