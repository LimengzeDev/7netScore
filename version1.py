import requests
from Crypto.Cipher import AES
from Crypto.Util.Padding import unpad
import base64
import json
import argparse
from datetime import datetime
import urllib3
import signal
import sys

# 禁用SSL警告
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

class ScoreQuery:
    def __init__(self):
        self.token = None
        self.cookie = "aliyungf_tc=4d349e80d18f8bdc4e515a6ac008b66009ef2bf65ec163469cff16959ac74a5a"
        self.login_url = "https://szone-my.7net.cc/login"
        self.score_url = "https://szone-score.7net.cc/Question/SubjectGrade"
        self.exam_url = "https://szone-score.7net.cc/exam/getClaimExams"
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
        self.should_exit = False
        signal.signal(signal.SIGINT, self.handle_exit)

    def handle_exit(self, signum, frame):
        print("\n检测到用户中断，正在安全退出...")
        self.should_exit = True
        sys.exit(0)

    def login(self):
        """登录获取token"""
        if self.should_exit:
            return False
            
        headers = self.base_headers.copy()
        headers['Cookie'] = self.cookie
        
        try:
            response = requests.post(
                self.login_url, 
                data=self.login_payload, 
                headers=headers,
                verify=False
            )
            response_data = response.json()
            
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
            if not self.login():
                raise Exception("无法获取token")
        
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

    def get_exams(self):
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
            response = requests.get(
                self.exam_url,
                params=params,
                headers=self.get_headers(),
                verify=False
            )
            response_data = response.json()
            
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

    def get_student_data(self, student_code, exam_guid):
        """获取单个学生数据"""
        if self.should_exit:
            return None
            
        payload = self.base_payload.copy()
        payload['studentCode'] = student_code
        payload['examGuid'] = exam_guid
        
        try:
            response = requests.post(
                self.score_url,
                data=payload,
                headers=self.get_headers(),
                verify=False
            )
            response_data = response.json()
            
            if response_data.get('status') == 200 and response_data['data'].get('isEncrypt', False):
                decrypted = self.decrypt_aes(response_data['data']['content'])
                return decrypted.get('report', {})
            elif response_data.get('status') == 200 and not response_data['data'].get('isEncrypt', False):
                # 处理未加密的响应
                return response_data['data'].get('report', {})
            else:
                print(f"请求失败! 状态: {response_data.get('status')}, 消息: {response_data.get('message')}")
                return None
        except Exception as e:
            print(f"请求出错: {str(e)}")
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
        has_physics = False
        has_history = False
        
        for subject in report.get('otherKM', []):
            km = subject.get('km', '')
            score = subject.get('score', '')
            rating = subject.get('rating', '')
            grade = subject.get('grade', '')
            
            if km == '物理':
                has_physics = True
            if km == '历史':
                has_history = True
            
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
        
        return {
            'score_value': score_value,
            'result_line': result_line,
            'has_physics': has_physics,
            'has_history': has_history,
            'total_students': report.get('total', 0)  # 添加考试总人数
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
            if student_num > 56:  # 每班最多50人
                student_num = 1
                class_num += 1
                if class_num > 37:  # 最多37个班
                    break

    def run(self):
        parser = argparse.ArgumentParser(description='学生成绩查询工具')
        parser.add_argument('--sc', help='指定学号查询单个学生成绩', type=str)
        parser.add_argument('--eg', help='指定examGuid用于请求', type=str)
        parser.add_argument('--c', help='查看所有考试列表', action='store_true')
        parser.add_argument('--n', help='自动生成学号范围查询(后接4位数字前缀)', type=str)
        args = parser.parse_args()

        # 获取考试列表
        exams = self.get_exams()
        
        if args.c:
            if exams:
                print("\n可用考试列表(按时间降序排列):")
                for i, exam in enumerate(exams, 1):
                    # 获取考试人数
                    exam_guid = exam['examGuid']
                    sample_report = self.get_student_data(exam['studentCode'], exam_guid)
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

        if args.sc:
            print(f"正在查询学号 {args.sc}，使用 examGuid: {exam_guid}")
            report = self.get_student_data(args.sc, exam_guid)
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
            print("开始查询，按Ctrl+C可中断...")
            
            results = []
            physics_missing = []
            history_missing = []
            processed_count = 0
            zero_score_count = 0  # 连续0分计数器
            
            try:
                for student_code in self.generate_student_codes(args.n):
                    if self.should_exit:
                        break
                        
                    processed_count += 1
                    print(f"\n正在处理第 {processed_count} 名学生: {student_code}...", end=' ')
                    
                    report = self.get_student_data(student_code, exam_guid)
                    if report:
                        # 检查myScore是否为0
                        if report.get('myScore', '0') == '0':
                            zero_score_count += 1
                            print(f"空成绩 (连续{zero_score_count}次)")
                            if zero_score_count >= 3:
                                print("\n检测到连续3个空成绩，自动切换到下一个班级...")
                                zero_score_count = 0
                                # 跳过当前班级剩余学生
                                while student_code[4:6] == student_code[4:6]:  # 跳过当前班级
                                    next_code = next(self.generate_student_codes(args.n))
                                    if next_code[4:6] != student_code[4:6]:
                                        student_code = next_code
                                        break
                                continue
                        else:
                            zero_score_count = 0  # 重置计数器
                        
                        result = self.process_student_report(report, student_code)
                        if result:
                            results.append((result['score_value'], result['result_line']))
                            if not result['has_physics']:
                                physics_missing.append((result['score_value'], result['result_line']))
                            if not result['has_history']:
                                history_missing.append((result['score_value'], result['result_line']))
                            print(f"完成! 总分: {result['score_value']}")
                    else:
                        print("失败!")
                    
            except KeyboardInterrupt:
                print("\n用户中断查询，正在处理已获取的数据...")
            
            if results:
                self.save_results(results, physics_missing, history_missing)
            else:
                print("未获取到有效学生数据")
        else:
            try:
                with open('students.txt', 'r', encoding='utf-8') as f:
                    total_students = sum(1 for line in f if line.strip())
            except FileNotFoundError:
                print("错误: 找不到students.txt文件")
                return

            print(f"共发现 {total_students} 名学生需要处理")

            results = []
            physics_missing = []
            history_missing = []
            processed_count = 0

            try:
                with open('students.txt', 'r', encoding='utf-8') as f:
                    for line in f:
                        if self.should_exit:
                            break
                            
                        line = line.strip()
                        if not line:
                            continue
                        
                        if '/' in line:
                            student_code, extra_info = line.split('/', 1)
                        else:
                            student_code = line
                            extra_info = ''
                        
                        student_code = student_code.strip()
                        processed_count += 1
                        
                        print(f"\n正在处理第 {processed_count}/{total_students} 名学生: {student_code}...", end=' ')
                        
                        report = self.get_student_data(student_code, exam_guid)
                        if report:
                            result = self.process_student_report(report, student_code, extra_info)
                            if result:
                                results.append((result['score_value'], result['result_line']))
                                if not result['has_physics']:
                                    physics_missing.append((result['score_value'], result['result_line']))
                                if not result['has_history']:
                                    history_missing.append((result['score_value'], result['result_line']))
                                print(f"完成! 总分: {result['score_value']}")
                        else:
                            print("失败!")
            except KeyboardInterrupt:
                print("\n用户中断处理，正在保存已获取的数据...")

            if results:
                self.save_results(results, physics_missing, history_missing)
            else:
                print("未获取到有效学生数据")

    def save_results(self, results, physics_missing, history_missing):
        """保存结果到文件"""
        def add_rank(sorted_list):
            ranked = []
            current_rank = 1
            for i, (score, line) in enumerate(sorted_list):
                if i > 0 and score == sorted_list[i-1][0]:
                    pass
                else:
                    current_rank = i + 1
                ranked.append(f"{current_rank}.{line}")
            return ranked

        results.sort(key=lambda x: x[0], reverse=True)
        physics_missing.sort(key=lambda x: x[0], reverse=True)
        history_missing.sort(key=lambda x: x[0], reverse=True)

        ranked_results = add_rank(results)
        ranked_physics_missing = add_rank(physics_missing)
        ranked_history_missing = add_rank(history_missing)

        with open('rank.txt', 'w', encoding='utf-8') as f:
            f.write('\n'.join(ranked_results))

        with open('rank_h.txt', 'w', encoding='utf-8') as f:
            f.write('\n'.join(ranked_physics_missing))

        with open('rank_s.txt', 'w', encoding='utf-8') as f:
            f.write('\n'.join(ranked_history_missing))

        print(f"\n处理完成! 共成功处理 {len(results)} 名学生")
        print(f"物理科目缺失: {len(physics_missing)} 名，已保存到 rank_h.txt")
        print(f"历史科目缺失: {len(history_missing)} 名，已保存到 rank_s.txt")
        print("完整排名已保存到 rank.txt")

if __name__ == "__main__":
    try:
        query = ScoreQuery()
        query.run()
    except KeyboardInterrupt:
        print("\n程序已由用户中断退出")
    except Exception as e:
        print(f"程序运行出错: {str(e)}")