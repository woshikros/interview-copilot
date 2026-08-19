# 数据格式与命令

所有命令通过：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File <plugin-root>\scripts\run.ps1 <command> [args]
```

命令返回 `{"ok":true,"result":...}`；失败返回 `{"ok":false,"error":"..."}` 并使用非零退出码。

## 常用命令

```text
doctor
snapshot
create-position --title TITLE --jd-file FILE
get-position --id POSITION_ID
save-rubric --position-id POSITION_ID --json-file FILE
add-candidate --position-id POSITION_ID --name NAME --resume-file FILE
set-resume-text --candidate-id CANDIDATE_ID --text-file FILE
list-candidates --position-id POSITION_ID
get-candidate --id CANDIDATE_ID
save-resume-analysis --candidate-id CANDIDATE_ID --json-file FILE
create-meeting --candidate-id ID --subject SUBJECT --start ISO --end ISO --consent-confirmed
sync-meeting --interview-id INTERVIEW_ID
get-interview --id INTERVIEW_ID
save-interview-analysis --interview-id INTERVIEW_ID --json-file FILE
update-question --id QUESTION_ID --status pending|asked|skipped --note NOTE
save-decision --interview-id ID --decision DECISION --note NOTE
close-position --id POSITION_ID
extend-retention --id POSITION_ID
purge
```

## 岗位评分标准

`save-rubric` 输入：

```json
{
  "role_summary": "岗位定位摘要",
  "criteria": [
    {
      "id": "core_skill",
      "title": "核心能力",
      "description": "可核验要求",
      "kind": "required",
      "weight": 20,
      "jd_evidence": "JD原文短句"
    }
  ],
  "prompt_version": "2026-08-v1"
}
```

程序会把必备项统一调整为总计70%，加分项总计30%；只有一类时总计100%。

## 简历分析

`save-resume-analysis` 输入：

```json
{
  "candidate_name": "姓名",
  "summary": "只基于简历证据的摘要",
  "assessments": [
    {
      "criterion_id": "core_skill",
      "rating": 0,
      "evidence": ["简历原文短句"],
      "gap": "需要面试核验的内容",
      "confidence": "low",
      "verified": false
    }
  ],
  "strengths": [],
  "risks": [],
  "questions": [
    {
      "criterion_id": "core_skill",
      "question": "主问题",
      "follow_up": "追问"
    }
  ],
  "prompt_version": "2026-08-v1"
}
```

评分口径：0无证据，1明显不足，2证据较弱，3部分满足，4较强证据，5具体且高度匹配。每项最多三条短引文，所有岗位标准必须有对应 assessment。

## 会后评估

`save-interview-analysis` 输入：

```json
{
  "summary": "面试证据摘要",
  "assessments": [
    {
      "criterion_id": "core_skill",
      "rating": 0,
      "evidence": ["候选人回答短句"],
      "gap": "尚未核验内容",
      "confidence": "low",
      "verified": false,
      "timestamp": "00:12:30",
      "answer_summary": "回答摘要"
    }
  ],
  "contradictions": [
    {
      "topic": "主题",
      "resume_claim": "简历表述",
      "interview_evidence": "回答表述",
      "timestamp": "00:12:30"
    }
  ],
  "unverified": [],
  "prompt_version": "2026-08-v1"
}
```

只引用候选人的回答。转写没有时间信息时写“时间未知”，不得伪造。

## 程序评分

- 单阶段分数：`Σ(标准权重 × 0到5评分 ÷ 5)`。
- 综合分：简历分40% + 面试分60%。
- 80分以上且没有必备项低于3：建议推进。
- 65至79分或存在尚未验证事项：补充核验。
- 低于65且有明确必备项缺口：谨慎推进。

这些标签只用于辅助查看，不能自动改变候选人的人工最终状态。
