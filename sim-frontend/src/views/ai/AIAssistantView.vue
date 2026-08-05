<template>
  <div class="ai-workbench">
    <div class="hero">
      <div>
        <div class="eyebrow">V6.0 阶段 6</div>
        <h2>AI 三项核心能力</h2>
        <p>配置验证、报告生成、实训教练均通过结构化输出和后端审计链路提供结果。</p>
      </div>
    </div>

    <el-tabs v-model="activeTab" class="ai-tabs">
      <el-tab-pane label="配置验证助手" name="validate">
        <div class="panel-grid">
          <el-card shadow="never" class="panel">
            <template #header>输入内容</template>
            <el-form label-width="92px">
              <el-form-item label="设备型号">
                <el-input v-model="validateForm.device_model" placeholder="NE40E / CE6857 / 通用" />
              </el-form-item>
              <el-form-item label="需求描述">
                <el-input
                  v-model="validateForm.natural_language"
                  type="textarea"
                  :rows="7"
                  placeholder="例如：为核心路由器配置 OSPF、接口地址和静态路由，并提示风险"
                />
              </el-form-item>
              <el-form-item label="待审查配置">
                <el-input
                  v-model="reviewForm.config_text"
                  type="textarea"
                  :rows="7"
                  placeholder="粘贴需要审查的华为 VRP 配置，例如 interface、IP、路由协议或 ACL 配置"
                />
              </el-form-item>
            </el-form>
            <div class="button-row">
              <el-button type="primary" :loading="validateLoading" @click="handleGenerateAndValidate">生成并校验</el-button>
              <el-button :loading="reviewLoading" @click="handleReview">配置审查</el-button>
            </div>
          </el-card>

          <div class="result-stack">
            <el-card v-if="validateResult" shadow="never" class="panel">
              <template #header>生成与校验结果</template>
              <div class="result-meta">
                <el-tag :type="validateResult.all_passed ? 'success' : 'warning'">
                  {{ validateResult.all_passed ? '校验通过' : '存在风险' }}
                </el-tag>
                <el-tag :type="riskTagType(validateResult.risk_level)" class="ml8">
                  {{ validateResult.risk_level || 'unknown' }}
                </el-tag>
              </div>
              <div class="block">
                <h4>CLI 命令</h4>
                <pre>{{ validateResult.commands.join('\n') || '无' }}</pre>
              </div>
              <div class="block">
                <h4>解释</h4>
                <p>{{ validateResult.explanation || '无' }}</p>
              </div>
              <div class="block" v-if="validateResult.warnings?.length">
                <h4>警告</h4>
                <el-alert
                  v-for="(warning, index) in validateResult.warnings"
                  :key="index"
                  type="warning"
                  :title="warning"
                  :closable="false"
                  class="mb8"
                />
              </div>
              <div class="block" v-if="validateResult.validation_suggestions?.length">
                <h4>验证建议</h4>
                <ul>
                  <li v-for="(item, index) in validateResult.validation_suggestions" :key="index">{{ item }}</li>
                </ul>
              </div>
              <el-table :data="validateResult.validation_results || []" stripe>
                <el-table-column prop="level" label="层级" width="100" />
                <el-table-column prop="command" label="命令" />
                <el-table-column label="结果" width="110">
                  <template #default="{ row }">
                    <el-tag :type="row.passed ? 'success' : 'danger'">{{ row.passed ? '通过' : '失败' }}</el-tag>
                  </template>
                </el-table-column>
                <el-table-column prop="message" label="说明" />
              </el-table>
            </el-card>

            <el-card v-if="reviewResult" shadow="never" class="panel">
              <template #header>配置审查结果</template>
              <div class="result-meta">
                <el-tag :type="riskTagType(reviewResult.risk_level)">
                  {{ reviewResult.risk_level || 'unknown' }}
                </el-tag>
              </div>
              <p><strong>总体评估：</strong>{{ reviewResult.summary }}</p>
              <div class="block" v-if="reviewResult.validation_suggestions?.length">
                <h4>验证建议</h4>
                <ul>
                  <li v-for="(item, index) in reviewResult.validation_suggestions" :key="index">{{ item }}</li>
                </ul>
              </div>
              <div class="block" v-if="reviewResult.warnings?.length">
                <h4>警告</h4>
                <ul>
                  <li v-for="(item, index) in reviewResult.warnings" :key="index">{{ item }}</li>
                </ul>
              </div>
              <el-table :data="reviewResult.issues || []" stripe>
                <el-table-column prop="severity" label="级别" width="90">
                  <template #default="{ row }">
                    <el-tag :type="row.severity === 'high' ? 'danger' : row.severity === 'medium' ? 'warning' : 'info'">
                      {{ row.severity }}
                    </el-tag>
                  </template>
                </el-table-column>
                <el-table-column prop="description" label="问题描述" />
                <el-table-column prop="suggestion" label="建议" />
              </el-table>
            </el-card>
          </div>
        </div>
      </el-tab-pane>

      <el-tab-pane label="报告助手" name="report">
        <div class="panel-grid single">
          <el-card shadow="never" class="panel">
            <template #header>报告输入</template>
            <el-form label-width="92px">
              <el-form-item label="标题">
                <el-input v-model="reportForm.title" placeholder="例如：核心网割接日报" />
              </el-form-item>
              <el-form-item label="上下文">
                <el-input v-model="reportForm.context" placeholder="可选：任务、拓扑、设备范围、时间窗口" />
              </el-form-item>
              <el-form-item label="原始材料">
                <el-input
                  v-model="reportForm.source_text"
                  type="textarea"
                  :rows="10"
                  placeholder="粘贴日志、差异、巡检摘要或事件经过"
                />
              </el-form-item>
            </el-form>
            <div class="button-row">
              <el-button type="primary" :loading="reportLoading" @click="handleGenerateReport">生成报告</el-button>
            </div>
          </el-card>

          <el-card v-if="reportResult" shadow="never" class="panel">
            <template #header>报告输出</template>
            <p><strong>摘要：</strong>{{ reportResult.summary }}</p>
            <div class="block" v-if="reportResult.key_findings?.length">
              <h4>关键发现</h4>
              <ul>
                <li v-for="(item, index) in reportResult.key_findings" :key="index">{{ item }}</li>
              </ul>
            </div>
            <div class="block" v-if="reportResult.root_causes?.length">
              <h4>根因</h4>
              <ul>
                <li v-for="(item, index) in reportResult.root_causes" :key="index">{{ item }}</li>
              </ul>
            </div>
            <div class="block" v-if="reportResult.impact_analysis?.length">
              <h4>影响分析</h4>
              <ul>
                <li v-for="(item, index) in reportResult.impact_analysis" :key="index">{{ item }}</li>
              </ul>
            </div>
            <div class="block" v-if="reportResult.recommendations?.length">
              <h4>建议</h4>
              <ul>
                <li v-for="(item, index) in reportResult.recommendations" :key="index">{{ item }}</li>
              </ul>
            </div>
            <div class="block">
              <h4>完整报告</h4>
              <pre>{{ reportResult.report_text }}</pre>
            </div>
          </el-card>
        </div>
      </el-tab-pane>

      <el-tab-pane label="实训教练" name="coach">
        <div class="panel-grid single">
          <el-card shadow="never" class="panel">
            <template #header>训练输入</template>
            <el-form label-width="92px">
              <el-form-item label="训练目标">
                <el-input v-model="coachForm.goal" placeholder="例如：完成接口地址配置并验证连通性" />
              </el-form-item>
              <el-form-item label="当前步骤">
                <el-input v-model="coachForm.current_step" placeholder="可选：当前已做到哪一步" />
              </el-form-item>
              <el-form-item label="历史记录">
                <el-input
                  v-model="coachForm.history"
                  type="textarea"
                  :rows="5"
                  placeholder="可选：已经执行过的命令、报错、观察到的状态"
                />
              </el-form-item>
              <el-form-item label="场景描述">
                <el-input
                  v-model="coachForm.scenario"
                  type="textarea"
                  :rows="8"
                  placeholder="描述设备、拓扑、错误信息、当前状态或训练任务要求"
                />
              </el-form-item>
            </el-form>
            <div class="button-row">
              <el-button type="primary" :loading="coachLoading" @click="handleCoach">生成教练建议</el-button>
            </div>
          </el-card>

          <el-card v-if="coachResult" shadow="never" class="panel">
            <template #header>教练输出</template>
            <p><strong>摘要：</strong>{{ coachResult.summary }}</p>
            <div class="block" v-if="coachResult.next_steps?.length">
              <h4>下一步</h4>
              <ul>
                <li v-for="(item, index) in coachResult.next_steps" :key="index">{{ item }}</li>
              </ul>
            </div>
            <div class="block" v-if="coachResult.corrections?.length">
              <h4>纠错建议</h4>
              <ul>
                <li v-for="(item, index) in coachResult.corrections" :key="index">{{ item }}</li>
              </ul>
            </div>
            <div class="block" v-if="coachResult.explanations?.length">
              <h4>知识解释</h4>
              <ul>
                <li v-for="(item, index) in coachResult.explanations" :key="index">{{ item }}</li>
              </ul>
            </div>
            <div class="block" v-if="coachResult.risk_notes?.length">
              <h4>风险提示</h4>
              <ul>
                <li v-for="(item, index) in coachResult.risk_notes" :key="index">{{ item }}</li>
              </ul>
            </div>
            <div class="block">
              <h4>完整教练说明</h4>
              <pre>{{ coachResult.coach_text }}</pre>
            </div>
          </el-card>
        </div>
      </el-tab-pane>
    </el-tabs>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { ElMessage } from 'element-plus/es/components/message/index'
import { generateAndValidate, reviewConfig, generateReport, coachTraining } from '@/api/ai'

const activeTab = ref<'validate' | 'report' | 'coach'>('validate')

const validateLoading = ref(false)
const reviewLoading = ref(false)
const reportLoading = ref(false)
const coachLoading = ref(false)

const validateForm = ref({
  device_model: 'NE40E',
  natural_language: '',
})

const reviewForm = ref({
  config_text: '',
})

const reportForm = ref({
  title: '',
  context: '',
  source_text: '',
})

const coachForm = ref({
  goal: '',
  scenario: '',
  current_step: '',
  history: '',
})

const validateResult = ref<any>(null)
const reviewResult = ref<any>(null)
const reportResult = ref<any>(null)
const coachResult = ref<any>(null)

const riskTagType = (risk?: string) => {
  if (risk === 'safe') return 'success'
  if (risk === 'warning') return 'warning'
  if (risk === 'dangerous') return 'danger'
  return 'info'
}

const handleGenerateAndValidate = async () => {
  if (!validateForm.value.natural_language.trim()) {
    ElMessage.warning('请输入需求描述')
    return
  }
  validateLoading.value = true
  try {
    validateResult.value = await generateAndValidate({
      natural_language: validateForm.value.natural_language,
      device_model: validateForm.value.device_model,
    })
    activeTab.value = 'validate'
  } catch (error: any) {
    const msg = error?.response?.data?.detail || error?.message || '生成失败，请稍后重试'
    ElMessage.error(msg)
  } finally {
    validateLoading.value = false
  }
}

const handleReview = async () => {
  if (!reviewForm.value.config_text.trim()) {
    ElMessage.warning('请输入待审查配置')
    return
  }
  reviewLoading.value = true
  try {
    reviewResult.value = await reviewConfig({
      config_text: reviewForm.value.config_text,
      device_model: validateForm.value.device_model,
    })
    activeTab.value = 'validate'
  } catch (error: any) {
    const msg = error?.response?.data?.detail || error?.message || '审查失败，请稍后重试'
    ElMessage.error(msg)
  } finally {
    reviewLoading.value = false
  }
}

const handleGenerateReport = async () => {
  if (!reportForm.value.title.trim() || !reportForm.value.source_text.trim()) {
    ElMessage.warning('请填写标题和原始材料')
    return
  }
  reportLoading.value = true
  try {
    reportResult.value = await generateReport({
      title: reportForm.value.title,
      source_text: reportForm.value.source_text,
      context: reportForm.value.context || undefined,
    })
    activeTab.value = 'report'
  } catch (error: any) {
    const msg = error?.response?.data?.detail || error?.message || '报告生成失败，请稍后重试'
    ElMessage.error(msg)
  } finally {
    reportLoading.value = false
  }
}

const handleCoach = async () => {
  if (!coachForm.value.goal.trim() || !coachForm.value.scenario.trim()) {
    ElMessage.warning('请填写训练目标和场景描述')
    return
  }
  coachLoading.value = true
  try {
    coachResult.value = await coachTraining({
      goal: coachForm.value.goal,
      scenario: coachForm.value.scenario,
      current_step: coachForm.value.current_step || undefined,
      history: coachForm.value.history || undefined,
    })
    activeTab.value = 'coach'
  } catch (error: any) {
    const msg = error?.response?.data?.detail || error?.message || '建议生成失败，请稍后重试'
    ElMessage.error(msg)
  } finally {
    coachLoading.value = false
  }
}
</script>

<style scoped>
.ai-workbench {
  padding: 18px;
  display: flex;
  flex-direction: column;
  gap: 18px;
  background:
    radial-gradient(circle at top left, rgba(64, 158, 255, 0.14), transparent 30%),
    linear-gradient(180deg, #f7f9fc 0%, #eef3fb 100%);
  min-height: 100%;
}

.hero {
  display: flex;
  justify-content: space-between;
  align-items: end;
  gap: 16px;
  padding: 22px 24px;
  border-radius: 20px;
  background: #0f172a;
  color: #eef2ff;
  box-shadow: 0 20px 40px rgba(15, 23, 42, 0.15);
}

.hero h2 {
  margin: 4px 0 8px;
  font-size: 28px;
  line-height: 1.1;
}

.hero p {
  margin: 0;
  color: rgba(238, 242, 255, 0.8);
}

.eyebrow {
  text-transform: uppercase;
  letter-spacing: 0.12em;
  font-size: 12px;
  color: #93c5fd;
}

.ai-tabs :deep(.el-tabs__header) {
  margin: 0 0 14px;
}

.panel-grid {
  display: grid;
  grid-template-columns: 1fr 1.2fr;
  gap: 16px;
}

.panel-grid.single {
  grid-template-columns: 1fr;
}

.panel {
  border-radius: 18px;
}

.button-row {
  display: flex;
  gap: 12px;
  margin-top: 8px;
}

.result-stack {
  display: grid;
  gap: 16px;
}

.result-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 12px;
}

.ml8 {
  margin-left: 8px;
}

.block {
  margin-bottom: 16px;
}

.block h4 {
  margin: 0 0 8px;
  font-size: 15px;
}

.block pre {
  margin: 0;
  padding: 14px;
  border-radius: 12px;
  background: #0b1220;
  color: #dbeafe;
  white-space: pre-wrap;
  word-break: break-word;
  line-height: 1.6;
}

.block ul {
  margin: 0;
  padding-left: 18px;
}

.mb8 {
  margin-bottom: 8px;
}

@media (max-width: 1024px) {
  .panel-grid {
    grid-template-columns: 1fr;
  }

  .hero {
    flex-direction: column;
    align-items: start;
  }
}
</style>
