import asyncio
import aiohttp
from Crypto.Cipher import AES
from Crypto.Util.Padding import unpad
import base64
import json
import argparse
from datetime import datetime
import ssl
import certifi
import signal
import sys
from collections import defaultdict
import time
import csv
import os  # 添加os模块用于创建目录
try:
    import xlwt
    HAS_XLS_MODULE = True
except ImportError:
    HAS_XLS_MODULE = False

# 禁用SSL警告
import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

class ScoreQuery:
    def __init__(self):
        self.token = None
        self.cookie = "aliyungf_tc=4d349e80d18f8bdc4e515a6ac008b66009ef2bf65ec163469cff16959ac74a5a"
        self.login_url = "https://szone-my.7net.cc/login"
        self.score_url = "https://szone-score.7net.cc/Question/SubjectGrade"
        self.exam_url = "https://szone-score.7net.cc/exam/getClaimExams"
        self.name_query_url = "https://szone-score.7net.cc/Question/SubjectRead"  # 姓名查询API
        self.login_payload = {
            'password': "MTIzNDU2Nzg5e01UZ3lNalUyTURVME1qRjdjM3B2Ym1WOX0=",
            'userCode': "13803504690"
        }
        self.base_headers = {
            'User-Agent': "Mozilla/5.0 (Linux; Android 13; DY101 Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/113.0.5672.136 Safari/537.36",
            'Accept-Encoding': "gzip",
            'accept-charset': "UTF-8",
            'version': "4.5.0"
        }
        self.base_payload = {
            'schoolRuCode': "3601002",
            'subject': "总分",
            'ruCode': "3601002",
            'examType': "2",
            'examSchoolGuid': "d5a1557c-ba46-4c4f-949f-c6fb0a153626",
            'isMock': "false",
            'grade': "G1",
            'studentName': "test",
            'vip': "1",
            'compareClassAvg': "1",
            'schoolGuid': "d5a1557c-ba46-4c4f-949f-c6fb0a153626",
            'subjectCount': "6"
        }
        self.name_query_payload_template = {
            'examGuid': "",
            'code': "0",
            'question': '{"asiresponse":"7e7b874b-2d29-46c0-b586-93180ca7ab26"}',
            'studentCode': "",
            'subject': "语文",
            'srcSubject': "语文",
            'schoolRuCode': "3601002",
            'myScore': "0",
            'isUnion': "false",
            'ruCode': "3601002",
            'examType': "2",
            'examSchoolGuid': "d5a1557c-ba46-4c4f-949f-c6fb0a153626",
            'isMock': "false",
            'unitCode': "",
            'grade': "G1",
            'studentName': "",
            'fullScore': "150",
            'vip': "1",
            'compareClassAvg': "1",
            'schoolGuid': "d5a1557c-ba46-4c4f-949f-c6fb0a153626",
            'ths': "",
            'subjectCount': "6"
        }
        self.should_exit = False
        signal.signal(signal.SIGINT, self.handle_exit)
        self.timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # 异步请求配置
        self.MAX_CONCURRENT = 50  # 并发请求数
        self.REQUEST_TIMEOUT = 15  # 请求超时时间(秒)
        self.RETRIES = 2  # 失败重试次数
        self.ssl_context = ssl.create_default_context(cafile=certifi.where())
        self.session = None  # 将在异步上下文中初始化
        self.semaphore = None  # 并发控制信号量
        
    def handle_exit(self, signum, frame):
        print("\n检测到用户中断，正在安全退出...")
        self.should_exit = True
        sys.exit(0)

    async def create_session(self):
        """创建异步HTTP会话"""
        self.session = aiohttp.ClientSession(
            connector=aiohttp.TCPConnector(
                ssl=self.ssl_context,
                limit_per_host=self.MAX_CONCURRENT
            ),
            timeout=aiohttp.ClientTimeout(total=self.REQUEST_TIMEOUT)
        )
        self.semaphore = asyncio.Semaphore(self.MAX_CONCURRENT)

    async def close_session(self):
        """关闭异步HTTP会话"""
        if self.session:
            await self.session.close()
            self.session = None

    async def login(self):
        """登录获取token"""
        if self.should_exit:
            return False
            
        headers = self.base_headers.copy()
        headers['Cookie'] = self.cookie
        
        try:
            async with self.session.post(
                self.login_url, 
                data=self.login_payload, 
                headers=headers,
                ssl=self.ssl_context
            ) as response:
                # 获取响应内容类型
                content_type = response.headers.get('Content-Type', '').lower()
                
                # 处理不同类型的响应内容
                if 'application/json' in content_type:
                    response_data = await response.json()
                else:
                    # 对于非JSON响应，先获取文本内容然后尝试解析JSON
                    text = await response.text()
                    try:
                        response_data = json.loads(text)
                    except json.JSONDecodeError:
                        # 如果解析失败，记录原始响应内容
                        print(f"登录返回非JSON格式响应: {text[:200]}...")
                        return False
                
                if response_data.get('status') == 200:
                    self.token = response_data['data']['token']
                    print("Token获取成功")
                    return True
                else:
                    print(f"登录失败! 状态: {response_data.get('status')}, 消息: {response_data.get('message')}")
                    return False
        except Exception as e:
            print(f"登录出错: {str(e)}")
            return False

    def get_headers(self):
        """获取带token的headers"""
        if not self.token:
            raise Exception("Token未初始化")
        
        headers = self.base_headers.copy()
        headers['token'] = self.token
        headers['Cookie'] = self.cookie
        return headers

    def decrypt_aes(self, encrypted_data):
        """AES解密函数"""
        key = "c0f1a30cba2147949ee71cf71cba3c20"
        cipher = AES.new(key.encode('utf-8'), AES.MODE_ECB)
        decrypted = cipher.decrypt(base64.b64decode(encrypted_data))
        decrypted_unpadded = unpad(decrypted, AES.block_size).decode('utf-8')
        return json.loads(decrypted_unpadded)

    async def get_exams(self):
        """获取所有考试列表"""
        if self.should_exit:
            return None
            
        params = {
            'startIndex': 0,
            'rows': 5,
            'studentName': '李孟泽',
            'schoolGuid': 'd5a1557c-ba46-4c4f-949f-c6fb0a153626',
            'grade': 'G1'
        }
        
        try:
            async with self.session.get(
                self.exam_url,
                params=params,
                headers=self.get_headers(),
                ssl=self.ssl_context
            ) as response:
                # 获取响应内容类型
                content_type = response.headers.get('Content-Type', '').lower()
                
                if 'application/json' in content_type:
                    response_data = await response.json()
                else:
                    # 对于非JSON响应，先获取文本内容然后尝试解析JSON
                    text = await response.text()
                    try:
                        response_data = json.loads(text)
                    except json.JSONDecodeError:
                        # 如果解析失败，记录原始响应内容
                        print(f"获取考试列表返回非JSON格式响应: {text[:200]}...")
                        return None
                
                if response_data.get('status') == 200 and response_data['data'].get('isEncrypt', False):
                    decrypted = self.decrypt_aes(response_data['data']['content'])
                    exams = decrypted.get('list', [])
                    
                    exams.sort(key=lambda x: datetime.strptime(x['time'], '%Y-%m-%d'), reverse=True)
                    return exams
                else:
                    print(f"获取考试列表失败! 状态: {response_data.get('status')}, 消息: {response_data.get('message')}")
                    return None
        except Exception as e:
            print(f"获取考试列表出错: {str(e)}")
            return None

    async def get_student_data(self, student_code, exam_guid):
        """获取单个学生数据"""
        if self.should_exit:
            return None
            
        payload = self.base_payload.copy()
        payload['studentCode'] = student_code
        payload['examGuid'] = exam_guid
        
        async with self.semaphore:  # 使用信号量控制并发
            for attempt in range(self.RETRIES + 1):
                try:
                    async with self.session.post(
                        self.score_url,
                        data=payload,
                        headers=self.get_headers(),
                        ssl=self.ssl_context
                    ) as response:
                        # 获取响应内容类型
                        content_type = response.headers.get('Content-Type', '').lower()
                        
                        if 'application/json' in content_type:
                            response_data = await response.json()
                        else:
                            # 对于非JSON响应，先获取文本内容然后尝试解析JSON
                            text = await response.text()
                            try:
                                response_data = json.loads(text)
                            except json.JSONDecodeError:
                                # 如果解析失败，记录原始响应内容
                                if attempt < self.RETRIES:
                                    await asyncio.sleep(1 * attempt)
                                    continue
                                print(f"获取学生数据返回非JSON格式响应: {text[:200]}...")
                                return None
                        
                        if response_data.get('status') == 200 and response_data['data'].get('isEncrypt', False):
                            decrypted = self.decrypt_aes(response_data['data']['content'])
                            return decrypted.get('report', {})
                        elif response_data.get('status') == 200 and not response_data['data'].get('isEncrypt', False):
                            # 处理未加密的响应
                            return response_data['data'].get('report', {})
                        else:
                            if attempt < self.RETRIES:
                                await asyncio.sleep(1 * attempt)
                                continue
                            return None
                except Exception as e:
                    if attempt < self.RETRIES:
                        await asyncio.sleep(1 * attempt)
                        continue
                    print(f"请求出错: {str(e)}")
                    return None
            return None

    async def get_student_name(self, student_code, exam_guid):
        """获取学生姓名"""
        if self.should_exit:
            return None
            
        payload = self.name_query_payload_template.copy()
        payload['studentCode'] = student_code
        payload['examGuid'] = exam_guid
        payload['unitCode'] = student_code[:4]  # 使用学号前4位作为unitCode
        
        async with self.semaphore:  # 使用信号量控制并发
            for attempt in range(self.RETRIES + 1):
                try:
                    async with self.session.post(
                        self.name_query_url,
                        data=payload,
                        headers=self.get_headers(),
                        ssl=self.ssl_context
                    ) as response:
                        # 获取响应内容类型
                        content_type = response.headers.get('Content-Type', '').lower()
                        
                        if 'application/json' in content_type:
                            response_data = await response.json()
                        else:
                            # 对于非JSON响应，先获取文本内容然后尝试解析JSON
                            text = await response.text()
                            try:
                                response_data = json.loads(text)
                            except json.JSONDecodeError:
                                # 如果解析失败，记录原始响应内容
                                if attempt < self.RETRIES:
                                    await asyncio.sleep(1 * attempt)
                                    continue
                                return None
                        
                        if response_data.get('status') == 200:
                            read_text = response_data['data'].get('read', '')
                            # 从响应文本中提取姓名（"同学"之前的文本）
                            if '同学' in read_text:
                                name = read_text.split('同学')[0]
                                return name
                            else:
                                return None
                        else:
                            if attempt < self.RETRIES:
                                await asyncio.sleep(1 * attempt)
                                continue
                            return None
                except Exception as e:
                    if attempt < self.RETRIES:
                        await asyncio.sleep(1 * attempt)
                        continue
                    return None
            return None

    def process_student_report(self, report, student_code, extra_info=""):
        """处理学生报告数据"""
        if not report:
            return None
        
        # 检查是否为无效学生(成绩为0)
        total_score = report.get('myScore', '0')
        if total_score == '0':
            return None
        
        total_rating = report.get('rating', '')
        total_grade = report.get('grade', '')
        
        result_line = f"{student_code}/{extra_info}|{total_score}|{total_grade}"
        if total_rating:
            result_line += f"|{total_rating}"
        
        subjects_info = {}
        subject_full_info = {}  # 存储完整的科目信息用于科目排名
        has_physics = False
        has_history = False
        subject_scores = {}  # 存储各科成绩用于计算平均分
        
        for subject in report.get('otherKM', []):
            km = subject.get('km', '')
            score = subject.get('score', '')
            rating = subject.get('rating', '')
            grade = subject.get('grade', '')
            
            if km == '物理':
                has_physics = True
            if km == '历史':
                has_history = True
            
            # 只记录分数不为0的科目
            if score != '0':
                subject_scores[km] = float(score)
                # 构建完整的科目信息字符串
                subject_str = score
                if grade:
                    subject_str += f",{grade}"
                if rating:
                    subject_str += f",{rating}"
                subject_full_info[km] = subject_str
            
            subject_data = f"{score},{grade}"
            if rating:
                subject_data += f",{rating}"
            subjects_info[km] = subject_data
        
        subject_order = ['语文', '数学', '英语', '物理', '化学', '生物', '历史', '政治', '地理']
        for subject in subject_order:
            if subject in subjects_info:
                result_line += f"|{subject}:{subjects_info[subject]}"
        
        try:
            score_value = float(total_score) if total_score else 0
        except ValueError:
            score_value = 0
        
        # 获取班级代码
        class_code = student_code[2:4] if len(student_code) >= 4 else "00"
        
        return {
            'score_value': score_value,
            'result_line': result_line,
            'has_physics': has_physics,
            'has_history': has_history,
            'total_students': report.get('total', 0),
            'class_code': class_code,  # 班级代码
            'subject_scores': subject_scores,  # 各科成绩
            'subject_full_info': subject_full_info,  # 完整的科目信息
            'student_code': student_code,  # 学号
            'extra_info': extra_info,  # 学生姓名
            'total_score': float(total_score) if total_score != '0' else None,  # 总分(排除0分)
            'total_grade': total_grade,  # 总分级
            'total_rating': total_rating  # 总评级
        }

    def generate_student_codes(self, prefix):
        """生成学号序列"""
        class_num = int(prefix[2:4])  # 获取班级号
        student_num = 1  # 从1号开始
        
        while True:
            # 生成学号格式：前4位+班级(2位)+学号(2位)
            student_code = f"{prefix[:2]}{class_num:02d}{student_num:02d}"
            yield student_code
            
            student_num += 1
            # 当学号后两位为60时切换到下一个班级
            if student_num > 60:
                student_num = 1
                class_num += 1
                if class_num > 37:  # 最多37个班
                    break

    def calculate_averages(self, results):
        """计算各类平均分"""
        averages = {
            'class_averages': [],
            'history_missing_avg': '',
            'physics_missing_avg': '',
            'school_avg': ''
        }
        
        # 按班级统计
        class_stats = defaultdict(lambda: {
            'total_scores': [],
            'subjects': defaultdict(list),
            'count': 0
        })
        
        # 历史缺失学生统计
        history_missing_stats = {
            'total_scores': [],
            'subjects': defaultdict(list),
            'count': 0
        }
        
        # 物理缺失学生统计
        physics_missing_stats = {
            'total_scores': [],
            'subjects': defaultdict(list),
            'count': 0
        }
        
        # 全校统计
        school_stats = {
            'total_scores': [],
            'subjects': defaultdict(list),
            'count': 0
        }
        
        for result in results:
            data = result[1]  # 获取学生数据
            
            # 班级统计
            class_code = data['class_code']
            if data['total_score'] is not None:
                class_stats[class_code]['total_scores'].append(data['total_score'])
                class_stats[class_code]['count'] += 1
                
                for subject, score in data['subject_scores'].items():
                    class_stats[class_code]['subjects'][subject].append(score)
            
            # 历史缺失学生统计
            if not data['has_history'] and data['total_score'] is not None:
                history_missing_stats['total_scores'].append(data['total_score'])
                history_missing_stats['count'] += 1
                
                for subject, score in data['subject_scores'].items():
                    history_missing_stats['subjects'][subject].append(score)
            
            # 物理缺失学生统计
            if not data['has_physics'] and data['total_score'] is not None:
                physics_missing_stats['total_scores'].append(data['total_score'])
                physics_missing_stats['count'] += 1
                
                for subject, score in data['subject_scores'].items():
                    physics_missing_stats['subjects'][subject].append(score)
            
            # 全校统计
            if data['total_score'] is not None:
                school_stats['total_scores'].append(data['total_score'])
                school_stats['count'] += 1
                
                for subject, score in data['subject_scores'].items():
                    school_stats['subjects'][subject].append(score)
        
        # 计算班级平均分
        for class_code, stats in sorted(class_stats.items()):
            if stats['count'] > 0:
                total_avg = round(sum(stats['total_scores']) / stats['count'], 2)
                subject_avgs = []
                
                for subject, scores in stats['subjects'].items():
                    if scores:
                        avg = round(sum(scores) / len(scores), 2)
                        subject_avgs.append(f"{subject}:{avg}")
                
                averages['class_averages'].append(
                    f"班级{class_code} ({stats['count']}人) - 总分平均: {total_avg} | " + " | ".join(subject_avgs))
        
        # 计算历史缺失学生平均分
        if history_missing_stats['count'] > 0:
            total_avg = round(sum(history_missing_stats['total_scores']) / history_missing_stats['count'], 2)
            subject_avgs = []
            
            for subject, scores in history_missing_stats['subjects'].items():
                if scores:
                    avg = round(sum(scores) / len(scores), 2)
                    subject_avgs.append(f"{subject}:{avg}")
            
            averages['history_missing_avg'] = (
                f"理科学生 ({history_missing_stats['count']}人) - 总分平均: {total_avg} | " + 
                " | ".join(subject_avgs))
        
        # 计算物理缺失学生平均分
        if physics_missing_stats['count'] > 0:
            total_avg = round(sum(physics_missing_stats['total_scores']) / physics_missing_stats['count'], 2)
            subject_avgs = []
            
            for subject, scores in physics_missing_stats['subjects'].items():
                if scores:
                    avg = round(sum(scores) / len(scores), 2)
                    subject_avgs.append(f"{subject}:{avg}")
            
            averages['physics_missing_avg'] = (
                f"文科学生 ({physics_missing_stats['count']}人) - 总分平均: {total_avg} | " + 
                " | ".join(subject_avgs))
        
        # 计算全校平均分
        if school_stats['count'] > 0:
            total_avg = round(sum(school_stats['total_scores']) / school_stats['count'], 2)
            subject_avgs = []
            
            for subject, scores in school_stats['subjects'].items():
                if scores:
                    avg = round(sum(scores) / len(scores), 2)
                    subject_avgs.append(f"{subject}:{avg}")
            
            averages['school_avg'] = (
                f"全校 ({school_stats['count']}人) - 总分平均: {total_avg} | " + 
                " | ".join(subject_avgs))
        
        return averages

    def generate_subject_ranks(self, results):
        """生成各科目排名文件"""
        # 收集所有科目和学生数据
        subject_students = defaultdict(list)
        
        # 遍历所有学生数据
        for score_value, data in results:
            for subject, subject_str in data['subject_full_info'].items():
                # 获取该科目成绩
                subject_score = data['subject_scores'][subject]
                student_id = data['student_code']
                extra_info = data['extra_info']
                
                # 添加学生标识符
                if extra_info:
                    student_identifier = f"{student_id}/{extra_info}"
                else:
                    student_identifier = student_id
                
                # 添加到科目列表
                subject_students[subject].append((subject_score, student_identifier, subject_str))
        
        # 处理每个科目
        for subject, students in subject_students.items():
            # 按成绩降序排序
            students.sort(key=lambda x: x[0], reverse=True)
            
            # 生成排名
            ranked_list = []
            current_rank = 1
            prev_score = -1
            
            for idx, (score, student_id, subject_str) in enumerate(students):
                # 处理相同分数同排名
                if score != prev_score:
                    current_rank = idx + 1
                
                # 构建行
                line = f"{current_rank}.{student_id}|{subject_str}"
                ranked_list.append(line)
                prev_score = score
            
            # 保存到文件
            subject_filename = f"subject_rank_{subject}_{self.timestamp}.txt"
            with open(subject_filename, 'w', encoding='utf-8') as f:
                f.write('\n'.join(ranked_list))
            
            print(f"科目 {subject} 排名已保存到 {subject_filename}")

    def add_averages_to_table(self, all_data, stats, headers, format_type, worksheet=None, row_offset=0):
        """在表格末尾添加平均分行"""
        if not all_data:
            return
        
        # 计算平均分行
        avg_row = ['平均分', '', '', '']
        
        # 添加总分平均
        if stats['total_scores']:
            total_avg = round(sum(stats['total_scores']) / len(stats['total_scores']), 2)
            avg_row.append(total_avg)
        else:
            avg_row.append('')
        
        # 添加空列（总分级和总评级）
        avg_row.extend(['', ''])
        
        # 添加各科目平均分
        subject_order = ['语文', '数学', '英语', '物理', '化学', '生物', '历史', '政治', '地理']
        for subject in subject_order:
            if subject in stats['subjects'] and stats['subjects'][subject]:
                subject_avg = round(sum(stats['subjects'][subject]) / len(stats['subjects'][subject]), 2)
                avg_row.append(subject_avg)
                avg_row.extend(['', ''])  # 科目等级和评级留空
            else:
                avg_row.extend(['', '', ''])  # 空值
        
        # 添加到数据
        all_data.append(avg_row)
        
        # 如果是XLS格式且提供了worksheet，直接写入
        if format_type == 'xls' and worksheet and HAS_XLS_MODULE:
            row_idx = len(all_data) - 1 + row_offset
            for col_idx, value in enumerate(avg_row):
                worksheet.write(row_idx, col_idx, value)

    def export_to_table(self, results, physics_missing, history_missing, format_type, by_class=False):
        """导出数据到表格文件"""
        if not results:
            print("没有数据可导出")
            return
        
        # 准备数据
        all_data = []
        subject_order = ['语文', '数学', '英语', '物理', '化学', '生物', '历史', '政治', '地理']
        
        # 添加表头
        headers = ['排名', '学号', '学生姓名', '总分', '总分级', '总评级']
        for subject in subject_order:
            headers.extend([f'{subject}成绩', f'{subject}等级', f'{subject}评级'])
        
        # 处理所有学生数据
        sorted_results = sorted(results, key=lambda x: x[0], reverse=True)
        
        current_rank = 1
        prev_score = -1
        
        for idx, (score_value, data) in enumerate(sorted_results):
            # 处理排名
            if score_value != prev_score:
                current_rank = idx + 1
            prev_score = score_value
            
            # 准备一行数据
            row = [
                current_rank,
                data['student_code'],
                data['extra_info'],
                data['total_score'],
                data['total_grade'],  # 使用总分级
                data['total_rating']   # 使用总评级
            ]
            
            # 添加各科成绩
            for subject in subject_order:
                if subject in data['subject_scores']:
                    score = data['subject_scores'][subject]
                    # 解析科目信息
                    subject_info = data['subject_full_info'][subject].split(',')
                    row.append(score)  # 成绩
                    row.append(subject_info[1] if len(subject_info) > 1 else '')  # 等级
                    row.append(subject_info[2] if len(subject_info) > 2 else '')  # 评级
                else:
                    row.extend(['', '', ''])  # 空值
            
            all_data.append(row)
        
        # 计算统计数据
        stats = {
            'total_scores': [],
            'subjects': defaultdict(list),
            'count': 0
        }
        
        for score_value, data in results:
            if data['total_score'] is not None:
                stats['total_scores'].append(data['total_score'])
                stats['count'] += 1
                
                for subject, score in data['subject_scores'].items():
                    stats['subjects'][subject].append(score)
        
        # 导出到文件
        filename = f"score_table_{self.timestamp}"
        
        if format_type == 'csv':
            filename += '.csv'
            with open(filename, 'w', newline='', encoding='utf-8-sig') as f:
                writer = csv.writer(f)
                writer.writerow(headers)
                writer.writerows(all_data)
                
                # 添加平均分行
                if stats['count'] > 0:
                    avg_row = ['平均分', '', '', '']
                    
                    # 添加总分平均
                    total_avg = round(sum(stats['total_scores']) / len(stats['total_scores']), 2)
                    avg_row.append(total_avg)
                    
                    # 添加空列（总分级和总评级）
                    avg_row.extend(['', ''])
                    
                    # 添加各科目平均分
                    for subject in subject_order:
                        if subject in stats['subjects'] and stats['subjects'][subject]:
                            subject_avg = round(sum(stats['subjects'][subject]) / len(stats['subjects'][subject]), 2)
                            avg_row.append(subject_avg)
                            avg_row.extend(['', ''])  # 科目等级和评级留空
                        else:
                            avg_row.extend(['', '', ''])  # 空值
                    
                    writer.writerow(avg_row)
            
            print(f"CSV表格已保存到 {filename}")
            
            # 如果启用了按班级分类，为每个班级生成单独的CSV文件
            if by_class:
                self.export_class_tables_csv(results, format_type)
            
        elif format_type == 'xls' and HAS_XLS_MODULE:
            filename += '.xls'
            workbook = xlwt.Workbook(encoding='utf-8')
            worksheet = workbook.add_sheet('全校成绩')
            
            # 写入表头
            for col, header in enumerate(headers):
                worksheet.write(0, col, header)
            
            # 写入数据
            for row_idx, row_data in enumerate(all_data, 1):
                for col_idx, value in enumerate(row_data):
                    worksheet.write(row_idx, col_idx, value)
            
            # 添加平均分行
            if stats['count'] > 0:
                avg_row = ['平均分', '', '', '']
                
                # 添加总分平均
                total_avg = round(sum(stats['total_scores']) / len(stats['total_scores']), 2)
                avg_row.append(total_avg)
                
                # 添加空列（总分级和总评级）
                avg_row.extend(['', ''])
                
                # 添加各科目平均分
                for subject in subject_order:
                    if subject in stats['subjects'] and stats['subjects'][subject]:
                        subject_avg = round(sum(stats['subjects'][subject]) / len(stats['subjects'][subject]), 2)
                        avg_row.append(subject_avg)
                        avg_row.extend(['', ''])  # 科目等级和评级留空
                    else:
                        avg_row.extend(['', '', ''])  # 空值
                
                # 写入平均分行
                row_idx = len(all_data) + 1
                for col_idx, value in enumerate(avg_row):
                    worksheet.write(row_idx, col_idx, value)
            
            # 如果启用了按班级分类，为每个班级生成单独的sheet
            if by_class:
                self.export_class_tables_xls(workbook, results)
            
            workbook.save(filename)
            print(f"XLS表格已保存到 {filename}")
            
        elif format_type == 'xls' and not HAS_XLS_MODULE:
            print("警告: 未安装xlwt模块，无法生成XLS文件。请安装: pip install xlwt")
            
        # 导出文科学生数据
        if physics_missing:
            filename_h = f"score_table_h_{self.timestamp}"
            
            # 计算文科学生统计数据
            h_stats = {
                'total_scores': [],
                'subjects': defaultdict(list),
                'count': 0
            }
            
            for score_value, data in physics_missing:
                if data['total_score'] is not None:
                    h_stats['total_scores'].append(data['total_score'])
                    h_stats['count'] += 1
                    
                    for subject, score in data['subject_scores'].items():
                        h_stats['subjects'][subject].append(score)
            
            if format_type == 'csv':
                filename_h += '.csv'
                with open(filename_h, 'w', newline='', encoding='utf-8-sig') as f:
                    writer = csv.writer(f)
                    writer.writerow(headers)
                    
                    # 处理文科学生数据
                    sorted_h = sorted(physics_missing, key=lambda x: x[0], reverse=True)
                    current_rank = 1
                    prev_score = -1
                    
                    h_data = []
                    for idx, (score_value, data) in enumerate(sorted_h):
                        if score_value != prev_score:
                            current_rank = idx + 1
                        prev_score = score_value
                        
                        row = [
                            current_rank,
                            data['student_code'],
                            data['extra_info'],
                            data['total_score'],
                            data['total_grade'],  # 使用总分级
                            data['total_rating']   # 使用总评级
                        ]
                        
                        for subject in subject_order:
                            if subject in data['subject_scores']:
                                score = data['subject_scores'][subject]
                                subject_info = data['subject_full_info'][subject].split(',')
                                row.append(score)
                                row.append(subject_info[1] if len(subject_info) > 1 else '')
                                row.append(subject_info[2] if len(subject_info) > 2 else '')
                            else:
                                row.extend(['', '', ''])
                        
                        h_data.append(row)
                        writer.writerow(row)
                    
                    # 添加平均分行
                    if h_stats['count'] > 0:
                        avg_row = ['平均分', '', '', '']
                        
                        # 添加总分平均
                        total_avg = round(sum(h_stats['total_scores']) / len(h_stats['total_scores']), 2)
                        avg_row.append(total_avg)
                        
                        # 添加空列（总分级和总评级）
                        avg_row.extend(['', ''])
                        
                        # 添加各科目平均分
                        for subject in subject_order:
                            if subject in h_stats['subjects'] and h_stats['subjects'][subject]:
                                subject_avg = round(sum(h_stats['subjects'][subject]) / len(h_stats['subjects'][subject]), 2)
                                avg_row.append(subject_avg)
                                avg_row.extend(['', ''])  # 科目等级和评级留空
                            else:
                                avg_row.extend(['', '', ''])  # 空值
                        
                        writer.writerow(avg_row)
                
                print(f"文科学生CSV表格已保存到 {filename_h}")
                
            elif format_type == 'xls' and HAS_XLS_MODULE:
                filename_h += '.xls'
                workbook_h = xlwt.Workbook(encoding='utf-8')
                worksheet_h = workbook_h.add_sheet('文科学生成绩表')
                
                # 写入表头
                for col, header in enumerate(headers):
                    worksheet_h.write(0, col, header)
                
                # 写入数据
                sorted_h = sorted(physics_missing, key=lambda x: x[0], reverse=True)
                current_rank = 1
                prev_score = -1
                
                h_data = []
                for row_idx, (score_value, data) in enumerate(sorted_h, 1):
                    if score_value != prev_score:
                        current_rank = row_idx
                    prev_score = score_value
                    
                    row = [
                        current_rank,
                        data['student_code'],
                        data['extra_info'],
                        data['total_score'],
                        data['total_grade'],  # 使用总分级
                        data['total_rating']   # 使用总评级
                    ]
                    
                    col_offset = 6
                    for subject in subject_order:
                        if subject in data['subject_scores']:
                            score = data['subject_scores'][subject]
                            subject_info = data['subject_full_info'][subject].split(',')
                            row.append(score)
                            row.append(subject_info[1] if len(subject_info) > 1 else '')
                            row.append(subject_info[2] if len(subject_info) > 2 else '')
                        else:
                            row.extend(['', '', ''])
                        col_offset += 3
                    
                    # 写入行
                    for col_idx, value in enumerate(row):
                        worksheet_h.write(row_idx, col_idx, value)
                    
                    h_data.append(row)
                
                # 添加平均分行
                if h_stats['count'] > 0:
                    avg_row = ['平均分', '', '', '']
                    
                    # 添加总分平均
                    total_avg = round(sum(h_stats['total_scores']) / len(h_stats['total_scores']), 2)
                    avg_row.append(total_avg)
                    
                    # 添加空列（总分级和总评级）
                    avg_row.extend(['', ''])
                    
                    # 添加各科目平均分
                    for subject in subject_order:
                        if subject in h_stats['subjects'] and h_stats['subjects'][subject]:
                            subject_avg = round(sum(h_stats['subjects'][subject]) / len(h_stats['subjects'][subject]), 2)
                            avg_row.append(subject_avg)
                            avg_row.extend(['', ''])  # 科目等级和评级留空
                        else:
                            avg_row.extend(['', '', ''])  # 空值
                    
                    # 写入平均分行
                    row_idx = len(h_data) + 1
                    for col_idx, value in enumerate(avg_row):
                        worksheet_h.write(row_idx, col_idx, value)
                
                workbook_h.save(filename_h)
                print(f"文科学生XLS表格已保存到 {filename_h}")
        
        # 导出理科学生数据
        if history_missing:
            filename_s = f"score_table_s_{self.timestamp}"
            
            # 计算理科学生统计数据
            s_stats = {
                'total_scores': [],
                'subjects': defaultdict(list),
                'count': 0
            }
            
            for score_value, data in history_missing:
                if data['total_score'] is not None:
                    s_stats['total_scores'].append(data['total_score'])
                    s_stats['count'] += 1
                    
                    for subject, score in data['subject_scores'].items():
                        s_stats['subjects'][subject].append(score)
            
            if format_type == 'csv':
                filename_s += '.csv'
                with open(filename_s, 'w', newline='', encoding='utf-8-sig') as f:
                    writer = csv.writer(f)
                    writer.writerow(headers)
                    
                    # 处理理科学生数据
                    sorted_s = sorted(history_missing, key=lambda x: x[0], reverse=True)
                    current_rank = 1
                    prev_score = -1
                    
                    s_data = []
                    for idx, (score_value, data) in enumerate(sorted_s):
                        if score_value != prev_score:
                            current_rank = idx + 1
                        prev_score = score_value
                        
                        row = [
                            current_rank,
                            data['student_code'],
                            data['extra_info'],
                            data['total_score'],
                            data['total_grade'],  # 使用总分级
                            data['total_rating']   # 使用总评级
                        ]
                        
                        for subject in subject_order:
                            if subject in data['subject_scores']:
                                score = data['subject_scores'][subject]
                                subject_info = data['subject_full_info'][subject].split(',')
                                row.append(score)
                                row.append(subject_info[1] if len(subject_info) > 1 else '')
                                row.append(subject_info[2] if len(subject_info) > 2 else '')
                            else:
                                row.extend(['', '', ''])
                        
                        s_data.append(row)
                        writer.writerow(row)
                    
                    # 添加平均分行
                    if s_stats['count'] > 0:
                        avg_row = ['平均分', '', '', '']
                        
                        # 添加总分平均
                        total_avg = round(sum(s_stats['total_scores']) / len(s_stats['total_scores']), 2)
                        avg_row.append(total_avg)
                        
                        # 添加空列（总分级和总评级）
                        avg_row.extend(['', ''])
                        
                        # 添加各科目平均分
                        for subject in subject_order:
                            if subject in s_stats['subjects'] and s_stats['subjects'][subject]:
                                subject_avg = round(sum(s_stats['subjects'][subject]) / len(s_stats['subjects'][subject]), 2)
                                avg_row.append(subject_avg)
                                avg_row.extend(['', ''])  # 科目等级和评级留空
                            else:
                                avg_row.extend(['', '', ''])  # 空值
                        
                        writer.writerow(avg_row)
                
                print(f"理科学生CSV表格已保存到 {filename_s}")
                
            elif format_type == 'xls' and HAS_XLS_MODULE:
                filename_s += '.xls'
                workbook_s = xlwt.Workbook(encoding='utf-8')
                worksheet_s = workbook_s.add_sheet('理科学生成绩表')
                
                # 写入表头
                for col, header in enumerate(headers):
                    worksheet_s.write(0, col, header)
                
                # 写入数据
                sorted_s = sorted(history_missing, key=lambda x: x[0], reverse=True)
                current_rank = 1
                prev_score = -1
                
                s_data = []
                for row_idx, (score_value, data) in enumerate(sorted_s, 1):
                    if score_value != prev_score:
                        current_rank = row_idx
                    prev_score = score_value
                    
                    row = [
                        current_rank,
                        data['student_code'],
                        data['extra_info'],
                        data['total_score'],
                        data['total_grade'],  # 使用总分级
                        data['total_rating']   # 使用总评级
                    ]
                    
                    col_offset = 6
                    for subject in subject_order:
                        if subject in data['subject_scores']:
                            score = data['subject_scores'][subject]
                            subject_info = data['subject_full_info'][subject].split(',')
                            row.append(score)
                            row.append(subject_info[1] if len(subject_info) > 1 else '')
                            row.append(subject_info[2] if len(subject_info) > 2 else '')
                        else:
                            row.extend(['', '', ''])
                        col_offset += 3
                    
                    # 写入行
                    for col_idx, value in enumerate(row):
                        worksheet_s.write(row_idx, col_idx, value)
                    
                    s_data.append(row)
                
                # 添加平均分行
                if s_stats['count'] > 0:
                    avg_row = ['平均分', '', '', '']
                    
                    # 添加总分平均
                    total_avg = round(sum(s_stats['total_scores']) / len(s_stats['total_scores']), 2)
                    avg_row.append(total_avg)
                    
                    # 添加空列（总分级和总评级）
                    avg_row.extend(['', ''])
                    
                    # 添加各科目平均分
                    for subject in subject_order:
                        if subject in s_stats['subjects'] and s_stats['subjects'][subject]:
                            subject_avg = round(sum(s_stats['subjects'][subject]) / len(s_stats['subjects'][subject]), 2)
                            avg_row.append(subject_avg)
                            avg_row.extend(['', ''])  # 科目等级和评级留空
                        else:
                            avg_row.extend(['', '', ''])  # 空值
                    
                    # 写入平均分行
                    row_idx = len(s_data) + 1
                    for col_idx, value in enumerate(avg_row):
                        worksheet_s.write(row_idx, col_idx, value)
                
                workbook_s.save(filename_s)
                print(f"理科学生XLS表格已保存到 {filename_s}")

    def export_class_tables_csv(self, results, format_type):
        """为每个班级生成单独的CSV表格"""
        # 按班级分组
        class_groups = defaultdict(list)
        for score_value, data in results:
            class_code = data['class_code']
            class_groups[class_code].append((score_value, data))
        
        # 按照班级号从小到大排序
        sorted_class_codes = sorted(class_groups.keys(), key=lambda x: int(x))
        
        # 为每个班级生成CSV文件
        for class_code in sorted_class_codes:
            class_results = class_groups[class_code]
            class_filename = f"score_table_class_{class_code}_{self.timestamp}.csv"
            
            # 准备数据
            class_data = []
            subject_order = ['语文', '数学', '英语', '物理', '化学', '生物', '历史', '政治', '地理']
            
            # 添加表头
            headers = ['排名', '学号', '学生姓名', '总分', '总分级', '总评级']
            for subject in subject_order:
                headers.extend([f'{subject}成绩', f'{subject}等级', f'{subject}评级'])
            
            # 处理班级学生数据
            sorted_class = sorted(class_results, key=lambda x: x[0], reverse=True)
            
            current_rank = 1
            prev_score = -1
            
            for idx, (score_value, data) in enumerate(sorted_class):
                # 处理排名
                if score_value != prev_score:
                    current_rank = idx + 1
                prev_score = score_value
                
                # 准备一行数据
                row = [
                    current_rank,
                    data['student_code'],
                    data['extra_info'],
                    data['total_score'],
                    data['total_grade'],
                    data['total_rating']
                ]
                
                # 添加各科成绩
                for subject in subject_order:
                    if subject in data['subject_scores']:
                        score = data['subject_scores'][subject]
                        # 解析科目信息
                        subject_info = data['subject_full_info'][subject].split(',')
                        row.append(score)  # 成绩
                        row.append(subject_info[1] if len(subject_info) > 1 else '')  # 等级
                        row.append(subject_info[2] if len(subject_info) > 2 else '')  # 评级
                    else:
                        row.extend(['', '', ''])  # 空值
                
                class_data.append(row)
            
            # 计算班级统计数据
            class_stats = {
                'total_scores': [],
                'subjects': defaultdict(list),
                'count': 0
            }
            
            for score_value, data in class_results:
                if data['total_score'] is not None:
                    class_stats['total_scores'].append(data['total_score'])
                    class_stats['count'] += 1
                    
                    for subject, score in data['subject_scores'].items():
                        class_stats['subjects'][subject].append(score)
            
            # 写入CSV文件
            with open(class_filename, 'w', newline='', encoding='utf-8-sig') as f:
                writer = csv.writer(f)
                writer.writerow(headers)
                writer.writerows(class_data)
                
                # 添加平均分行
                if class_stats['count'] > 0:
                    avg_row = ['平均分', '', '', '']
                    
                    # 添加总分平均
                    total_avg = round(sum(class_stats['total_scores']) / len(class_stats['total_scores']), 2)
                    avg_row.append(total_avg)
                    
                    # 添加空列（总分级和总评级）
                    avg_row.extend(['', ''])
                    
                    # 添加各科目平均分
                    for subject in subject_order:
                        if subject in class_stats['subjects'] and class_stats['subjects'][subject]:
                            subject_avg = round(sum(class_stats['subjects'][subject]) / len(class_stats['subjects'][subject]), 2)
                            avg_row.append(subject_avg)
                            avg_row.extend(['', ''])  # 科目等级和评级留空
                        else:
                            avg_row.extend(['', '', ''])  # 空值
                    
                    writer.writerow(avg_row)
            
            print(f"班级 {class_code} CSV表格已保存到 {class_filename}")

    def export_class_tables_xls(self, workbook, results):
        """为每个班级生成单独的XLS sheet"""
        # 按班级分组
        class_groups = defaultdict(list)
        for score_value, data in results:
            class_code = data['class_code']
            class_groups[class_code].append((score_value, data))
        
        # 按照班级号从小到大排序
        sorted_class_codes = sorted(class_groups.keys(), key=lambda x: int(x))
        
        # 为每个班级生成sheet
        for class_code in sorted_class_codes:
            class_results = class_groups[class_code]
            worksheet = workbook.add_sheet(f'班级{class_code}')
            
            # 准备数据
            class_data = []
            subject_order = ['语文', '数学', '英语', '物理', '化学', '生物', '历史', '政治', '地理']
            
            # 添加表头
            headers = ['排名', '学号', '学生姓名', '总分', '总分级', '总评级']
            for subject in subject_order:
                headers.extend([f'{subject}成绩', f'{subject}等级', f'{subject}评级'])
            
            # 写入表头
            for col, header in enumerate(headers):
                worksheet.write(0, col, header)
            
            # 处理班级学生数据
            sorted_class = sorted(class_results, key=lambda x: x[0], reverse=True)
            
            current_rank = 1
            prev_score = -1
            
            for idx, (score_value, data) in enumerate(sorted_class):
                # 处理排名
                if score_value != prev_score:
                    current_rank = idx + 1
                prev_score = score_value
                
                # 准备一行数据
                row = [
                    current_rank,
                    data['student_code'],
                    data['extra_info'],
                    data['total_score'],
                    data['total_grade'],
                    data['total_rating']
                ]
                
                # 添加各科成绩
                for subject in subject_order:
                    if subject in data['subject_scores']:
                        score = data['subject_scores'][subject]
                        # 解析科目信息
                        subject_info = data['subject_full_info'][subject].split(',')
                        row.append(score)  # 成绩
                        row.append(subject_info[1] if len(subject_info) > 1 else '')  # 等级
                        row.append(subject_info[2] if len(subject_info) > 2 else '')  # 评级
                    else:
                        row.extend(['', '', ''])  # 空值
                
                class_data.append(row)
            
            # 写入数据
            for row_idx, row_data in enumerate(class_data, 1):
                for col_idx, value in enumerate(row_data):
                    worksheet.write(row_idx, col_idx, value)
            
            # 计算班级统计数据
            class_stats = {
                'total_scores': [],
                'subjects': defaultdict(list),
                'count': 0
            }
            
            for score_value, data in class_results:
                if data['total_score'] is not None:
                    class_stats['total_scores'].append(data['total_score'])
                    class_stats['count'] += 1
                    
                    for subject, score in data['subject_scores'].items():
                        class_stats['subjects'][subject].append(score)
            
            # 添加平均分行
            if class_stats['count'] > 0:
                avg_row = ['平均分', '', '', '']
                
                # 添加总分平均
                total_avg = round(sum(class_stats['total_scores']) / len(class_stats['total_scores']), 2)
                avg_row.append(total_avg)
                
                # 添加空列（总分级和总评级）
                avg_row.extend(['', ''])
                
                # 添加各科目平均分
                for subject in subject_order:
                    if subject in class_stats['subjects'] and class_stats['subjects'][subject]:
                        subject_avg = round(sum(class_stats['subjects'][subject]) / len(class_stats['subjects'][subject]), 2)
                        avg_row.append(subject_avg)
                        avg_row.extend(['', ''])  # 科目等级和评级留空
                    else:
                        avg_row.extend(['', '', ''])  # 空值
                
                # 写入平均分行
                row_idx = len(class_data) + 1
                for col_idx, value in enumerate(avg_row):
                    worksheet.write(row_idx, col_idx, value)
            
            print(f"班级 {class_code} sheet已添加到工作簿")

    def save_results(self, results, physics_missing, history_missing, form_format=None, by_class=False):
        """保存结果到文件"""
        def add_rank(sorted_list):
            ranked = []
            current_rank = 1
            for i, (score, data) in enumerate(sorted_list):
                if i > 0 and score == sorted_list[i-1][0]:
                    pass
                else:
                    current_rank = i + 1
                ranked.append(f"{current_rank}.{data['result_line']}")
            return ranked

        # 排序
        results.sort(key=lambda x: x[0], reverse=True)
        physics_missing.sort(key=lambda x: x[0], reverse=True)
        history_missing.sort(key=lambda x: x[0], reverse=True)

        # 生成排名
        ranked_results = add_rank(results)
        ranked_physics_missing = add_rank(physics_missing)
        ranked_history_missing = add_rank(history_missing)
        
        # 添加时间戳到文件名
        rank_filename = f"rank_{self.timestamp}.txt"
        rank_h_filename = f"rank_h_{self.timestamp}.txt"
        rank_s_filename = f"rank_s_{self.timestamp}.txt"
        
        # 计算平均分
        averages = self.calculate_averages(results)

        # 写入文件
        with open(rank_filename, 'w', encoding='utf-8') as f:
            f.write('\n'.join(ranked_results))
            f.write('\n\n=== 平均分统计 ===\n')
            
            # 写入班级平均分
            if averages['class_averages']:
                f.write('\n班级平均分:\n')
                f.write('\n'.join(averages['class_averages']))
            
            # 写入历史缺失学生平均分
            if averages['history_missing_avg']:
                f.write('\n\n理科学生平均分:\n')
                f.write(averages['history_missing_avg'])
            
            # 写入物理缺失学生平均分
            if averages['physics_missing_avg']:
                f.write('\n\n文科学生平均分:\n')
                f.write(averages['physics_missing_avg'])
            
            # 写入全校平均分
            if averages['school_avg']:
                f.write('\n\n全校平均分:\n')
                f.write(averages['school_avg'])
                f.write('\n\n开发者:https://github.com/LimengzeDev')
                f.write('\n个人网站:https://lmzdev.surge.sh')

        with open(rank_h_filename, 'w', encoding='utf-8') as f:
            f.write('\n'.join(ranked_physics_missing))

        with open(rank_s_filename, 'w', encoding='utf-8') as f:
            f.write('\n'.join(ranked_history_missing))

        print(f"\n处理完成! 共成功处理 {len(results)} 名学生")
        print(f"文科: {len(physics_missing)} 名，已保存到 {rank_h_filename}")
        print(f"理科: {len(history_missing)} 名，已保存到 {rank_s_filename}")
        print(f"完整排名和平均分统计已保存到 {rank_filename}")
        
        # 生成各科目排名文件
        if len(results) > 0:
            self.generate_subject_ranks(results)
        
        # 如果指定了格式，则导出表格
        if form_format and form_format in ['csv', 'xls']:
            self.export_to_table(results, physics_missing, history_missing, form_format, by_class)
        
        # 如果启用了按班级分类，为每个班级生成单独的文件
        if by_class:
            self.save_class_results(results)

    def save_class_results(self, results):
        """为每个班级生成单独的排名文件"""
        # 按班级分组
        class_groups = defaultdict(list)
        for score_value, data in results:
            class_code = data['class_code']
            class_groups[class_code].append((score_value, data))
        
        # 创建class目录
        if not os.path.exists('class'):
            os.makedirs('class')
        
        # 按照班级号从小到大排序
        sorted_class_codes = sorted(class_groups.keys(), key=lambda x: int(x))
        
        # 为每个班级生成文件
        for class_code in sorted_class_codes:
            class_results = class_groups[class_code]
            # 排序
            class_results.sort(key=lambda x: x[0], reverse=True)
            
            # 生成排名
            ranked_class = []
            current_rank = 1
            for i, (score, data) in enumerate(class_results):
                if i > 0 and score == class_results[i-1][0]:
                    pass
                else:
                    current_rank = i + 1
                ranked_class.append(f"{current_rank}.{data['result_line']}")
            
            # 计算班级平均分
            class_stats = {
                'total_scores': [],
                'subjects': defaultdict(list),
                'count': 0
            }
            
            for score_value, data in class_results:
                if data['total_score'] is not None:
                    class_stats['total_scores'].append(data['total_score'])
                    class_stats['count'] += 1
                    
                    for subject, score in data['subject_scores'].items():
                        class_stats['subjects'][subject].append(score)
            
                        # 写入班级文件
            class_filename = f"class/class_{class_code}_{self.timestamp}.txt"
            with open(class_filename, 'w', encoding='utf-8') as f:
                f.write('\n'.join(ranked_class))
                f.write('\n\n=== 班级平均分 ===\n')
                
                if class_stats['count'] > 0:
                    total_avg = round(sum(class_stats['total_scores']) / class_stats['count'], 2)
                    f.write(f"总分平均: {total_avg}\n")
                    
                    subject_avgs = []
                    for subject, scores in class_stats['subjects'].items():
                        if scores:
                            avg = round(sum(scores) / len(scores), 2)
                            subject_avgs.append(f"{subject}: {avg}")
                    
                    if subject_avgs:
                        f.write(" | ".join(subject_avgs))
            
            print(f"班级 {class_code} 排名已保存到 {class_filename}")

    async def generate_student_file(self, exam_guid):
        """自动生成学生学号文件"""
        print("开始自动生成学生学号文件...")
        print(f"使用前缀: 2401，examGuid: {exam_guid}")
        
        results = []
        processed_count = 0
        start_time = time.time()
        
        # 生成所有学号
        student_codes = []
        generator = self.generate_student_codes("2401")
        for _ in range(37 * 60):  # 37个班级 * 60个学生
            student_codes.append(next(generator))
        
        tasks = []
        for student_code in student_codes:
            if self.should_exit:
                break
            tasks.append(self.process_student_async(
                student_code, exam_guid, results, [], [], ""
            ))
        
        # 批量执行任务
        if tasks:
            await asyncio.gather(*tasks)
        
        elapsed_time = time.time() - start_time
        print(f"\n查询完成! 耗时: {elapsed_time:.2f}秒, 共获取 {len(results)} 名学生数据")
        
        if not results:
            print("未获取到有效学生数据，无法生成学生文件")
            return False
        
        # 按班级和学号排序
        def sort_key(student_code):
            # 学号格式: 24010101，其中24是年级，01是班级，01是学号
            class_num = int(student_code[2:4])
            student_num = int(student_code[4:6])
            return (class_num, student_num)
        
        # 直接使用结果中的学生数据，只保存成功获取的学生
        sorted_students = sorted([(data['student_code'], data['extra_info']) for score_value, data in results], 
                                key=lambda x: sort_key(x[0]))
        
        # 写入新的学生文件
        with open('students_new.txt', 'w', encoding='utf-8') as f:
            for student_code, name in sorted_students:
                f.write(f"{student_code}/{name}\n")
        
        print(f"已生成新的学生文件: students_new.txt，共 {len(sorted_students)} 名学生")
        
        return True

    async def generate_student_file_with_names(self, exam_guid):
        """自动生成包含学生姓名的学号文件"""
        print("开始自动生成包含学生姓名的学号文件...")
        print(f"使用前缀: 2401，examGuid: {exam_guid}")
        
        # 生成所有学号
        student_codes = []
        generator = self.generate_student_codes("2401")
        for _ in range(37 * 60):  # 37个班级 * 60个学生
            student_codes.append(next(generator))
        
        # 获取学生姓名
        student_names = {}
        start_time = time.time()
        total_count = len(student_codes)
        
        print(f"开始获取 {total_count} 名学生的姓名...")
        
        tasks = []
        for student_code in student_codes:
            if self.should_exit:
                break
            tasks.append(self.get_student_name_async(student_code, exam_guid, student_names))
        
        # 批量执行任务
        if tasks:
            await asyncio.gather(*tasks)
        
        elapsed_time = time.time() - start_time
        print(f"\n姓名查询完成! 耗时: {elapsed_time:.2f}秒, 成功获取 {len(student_names)} 名学生姓名")
        
        # 只保留成功获取到姓名的学生（姓名不为None）
        valid_students = {code: name for code, name in student_names.items() if name is not None}
        
        if not valid_students:
            print("未获取到有效学生姓名，无法生成学生文件")
            return False
        
        # 按班级和学号排序
        def sort_key(student_code):
            # 学号格式: 24010101，其中24是年级，01是班级，01是学号
            class_num = int(student_code[2:4])
            student_num = int(student_code[4:6])
            return (class_num, student_num)
        
        sorted_students = sorted(valid_students.items(), key=lambda x: sort_key(x[0]))
        
        # 写入新的学生文件
        with open('students_new.txt', 'w', encoding='utf-8') as f:
            for student_code, name in sorted_students:
                f.write(f"{student_code}/{name}\n")
        
        print(f"已生成包含姓名的学生文件: students_new.txt，共 {len(sorted_students)} 名学生")
        
        # 统计
        print(f"成功获取姓名的学生: {len(valid_students)} 名")
        
        return True

    async def get_student_name_async(self, student_code, exam_guid, student_names):
        """异步获取学生姓名"""
        try:
            name = await self.get_student_name(student_code, exam_guid)
            # 只有成功获取到姓名时才保存
            if name:
                student_names[student_code] = name
                return True
            else:
                # 不保存没有获取到姓名的学生
                return False
        except Exception as e:
            print(f"获取学生 {student_code} 姓名出错: {str(e)}")
            # 不保存出错的学生
            return False

    async def process_with_new_file(self, exam_guid, form_format=None, by_class=False):
        """使用新生成的学生文件进行处理"""
        try:
            with open('students_new.txt', 'r', encoding='utf-8') as f:
                lines = [line.strip() for line in f if line.strip()]
                total_students = len(lines)
        except FileNotFoundError:
            print("错误: 找不到students_new.txt文件")
            return

        print(f"使用新学生文件，共 {total_students} 名学生需要处理")

        results = []
        physics_missing = []
        history_missing = []
        start_time = time.time()
        
        tasks = []
        for line in lines:
            if self.should_exit:
                break
                
            if '/' in line:
                student_code, extra_info = line.split('/', 1)
            else:
                student_code = line
                extra_info = ''
            
            student_code = student_code.strip()
            tasks.append(self.process_student_async(
                student_code, exam_guid, results, physics_missing, history_missing, extra_info
            ))
        
        # 批量执行任务
        if tasks:
            await asyncio.gather(*tasks)
        
        elapsed_time = time.time() - start_time
        print(f"\n查询完成! 耗时: {elapsed_time:.2f}秒, 平均速度: {len(results)/max(elapsed_time, 0.1):.2f}条/秒")
        
        if results:
            self.save_results(results, physics_missing, history_missing, form_format, by_class)
        else:
            print("未获取到有效学生数据")

    async def async_run(self):
        """异步运行主程序"""
        try:
            parser = argparse.ArgumentParser(description='学生成绩查询工具')
            parser.add_argument('--sc', help='指定学号查询单个学生成绩', type=str)
            parser.add_argument('--eg', help='指定examGuid用于请求', type=str)
            parser.add_argument('--c', help='查看所有考试列表', action='store_true')
            parser.add_argument('--n', help='自动生成学号范围查询(后接4位数字前缀)', type=str)
            parser.add_argument('--form', help='输出表格格式，可选csv或xls', type=str, choices=['csv', 'xls'])
            parser.add_argument('--class', help='按班级分类处理', action='store_true', dest='by_class')
            parser.add_argument('--auto', help='自动生成学生学号文件并处理', action='store_true')
            parser.add_argument('--auto-query', help='自动获取学生姓名并生成包含姓名的学生文件', action='store_true')  # 新增auto-query参数
            args = parser.parse_args()

            # 创建异步会话
            await self.create_session()
            
            # 登录获取token
            if not await self.login():
                print("无法获取token，程序退出")
                return

            # 获取考试列表
            exams = await self.get_exams()
            
            if args.c:
                if exams:
                    print("\n可用考试列表(按时间降序排列):")
                    for i, exam in enumerate(exams, 1):
                        # 获取考试人数
                        exam_guid = exam['examGuid']
                        sample_report = await self.get_student_data(exam['studentCode'], exam_guid)
                        total = sample_report.get('total', '未知') if sample_report else '未知'
                        
                        print(f"{i}. {exam['examName']} ({exam['type']})")
                        print(f"   时间: {exam['time']}")
                        print(f"   examGuid: {exam['examGuid']}")
                        print(f"   成绩: {exam.get('score', '无')}")
                        print(f"   参加人数: {total}\n")
                return

            exam_guid = args.eg
            if not exam_guid and exams:
                exam_guid = exams[0]['examGuid']
                print(f"自动使用最新考试: {exams[0]['examName']} ({exams[0]['time']})")
            
            if not exam_guid:
                print("错误: 未指定examGuid且无法获取考试列表")
                return

            self.base_payload['examGuid'] = exam_guid

            # 处理--auto-query参数
            if args.auto_query:
                print("=== 自动查询模式（获取学生姓名） ===")
                # 第一步：生成包含姓名的学生文件
                success = await self.generate_student_file_with_names(exam_guid)
                if not success:
                    return
                
                # 第二步：使用新文件进行处理
                print("\n=== 使用包含姓名的学生文件进行处理 ===")
                await self.process_with_new_file(exam_guid, args.form, args.by_class)
                return

            # 处理--auto参数
            if args.auto:
                print("=== 自动模式 ===")
                # 第一步：生成学生文件
                success = await self.generate_student_file(exam_guid)
                if not success:
                    return
                
                # 第二步：使用新文件进行处理
                print("\n=== 使用新学生文件进行处理 ===")
                await self.process_with_new_file(exam_guid, args.form, args.by_class)
                return

            if args.sc:
                print(f"正在查询学号 {args.sc}，使用 examGuid: {exam_guid}")
                report = await self.get_student_data(args.sc, exam_guid)
                if report:
                    result = self.process_student_report(report, args.sc)
                    if result:
                        print("\n查询结果:")
                        print(result['result_line'])
                        print(f"考试总人数: {result.get('total_students', '未知')}")
                else:
                    print("未能获取该学生数据")
            elif args.n:
                if len(args.n) != 4 or not args.n.isdigit():
                    print("错误: --n 参数需要4位数字前缀")
                    return
                    
                print(f"自动生成学号范围查询，前缀: {args.n}，使用 examGuid: {exam_guid}")
                print(f"最大并发数: {self.MAX_CONCURRENT}, 超时: {self.REQUEST_TIMEOUT}秒, 重试次数: {self.RETRIES}")
                print("开始查询，按Ctrl+C可中断...")
                
                results = []
                physics_missing = []
                history_missing = []
                processed_count = 0
                start_time = time.time()
                
                # 生成所有学号
                student_codes = []
                generator = self.generate_student_codes(args.n)
                for _ in range(37 * 60):  # 37个班级 * 60个学生
                    student_codes.append(next(generator))
                
                tasks = []
                for student_code in student_codes:
                    if self.should_exit:
                        break
                    tasks.append(self.process_student_async(
                        student_code, exam_guid, results, physics_missing, history_missing
                    ))
                
                # 批量执行任务
                if tasks:
                    await asyncio.gather(*tasks)
                
                elapsed_time = time.time() - start_time
                print(f"\n查询完成! 耗时: {elapsed_time:.2f}秒, 平均速度: {len(results)/max(elapsed_time, 0.1):.2f}条/秒")
                
                if results:
                    self.save_results(results, physics_missing, history_missing, args.form, args.by_class)
                else:
                    print("未获取到有效学生数据")
            else:
                try:
                    with open('students.txt', 'r', encoding='utf-8') as f:
                        lines = [line.strip() for line in f if line.strip()]
                        total_students = len(lines)
                except FileNotFoundError:
                    print("错误: 找不到students.txt文件")
                    return

                print(f"共发现 {total_students} 名学生需要处理")
                print(f"最大并发数: {self.MAX_CONCURRENT}, 超时: {self.REQUEST_TIMEOUT}秒, 重试次数: {self.RETRIES}")

                results = []
                physics_missing = []
                history_missing = []
                start_time = time.time()
                
                tasks = []
                for line in lines:
                    if self.should_exit:
                        break
                        
                    if '/' in line:
                        student_code, extra_info = line.split('/', 1)
                    else:
                        student_code = line
                        extra_info = ''
                    
                    student_code = student_code.strip()
                    tasks.append(self.process_student_async(
                        student_code, exam_guid, results, physics_missing, history_missing, extra_info
                    ))
                
                # 批量执行任务
                if tasks:
                    await asyncio.gather(*tasks)
                
                elapsed_time = time.time() - start_time
                print(f"\n查询完成! 耗时: {elapsed_time:.2f}秒, 平均速度: {len(results)/max(elapsed_time, 0.1):.2f}条/秒")
                
                if results:
                    self.save_results(results, physics_missing, history_missing, args.form, args.by_class)
                else:
                    print("未获取到有效学生数据")
        except Exception as e:
            print(f"程序运行出错: {str(e)}")
        finally:
            # 确保关闭会话
            await self.close_session()

    async def process_student_async(self, student_code, exam_guid, results, physics_missing, history_missing, extra_info=""):
        """异步处理单个学生"""
        try:
            report = await self.get_student_data(student_code, exam_guid)
            if report:
                result = self.process_student_report(report, student_code, extra_info)
                if result:
                    results.append((result['score_value'], result))
                    if not result['has_physics']:
                        physics_missing.append((result['score_value'], result))
                    if not result['has_history']:
                        history_missing.append((result['score_value'], result))
                    return True
            return False
        except Exception as e:
            print(f"处理学生 {student_code} 出错: {str(e)}")
            return False

if __name__ == "__main__":
    try:
        query = ScoreQuery()
        asyncio.run(query.async_run())
    except KeyboardInterrupt:
        print("\n程序已由用户中断退出")
    except Exception as e:
        print(f"程序运行出错: {str(e)}")