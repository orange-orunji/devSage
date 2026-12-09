<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useAuth } from '../composables/useAuth'
const emit = defineEmits(['back'])
const { apiFetch, username } = useAuth()
const workspace = reactive({ skills: [], tickets: [], notices: [] })
const page = ref('skills')
const stage = ref(0)
const busy = ref(false)
const error = ref('')
const selected = ref(null)
const correction = ref('')
const sources = ref([])
const form = reactive({ name: '', service: '', version: '', example: '', cause: '', reply: '', on_call: username.value, steps: ['search', 'draft'] })
const ticket = reactive({ service: '', version: '', reporter: username.value, text: '' })
const statusLabels = { draft: '草稿', published: '已发布', pending_approval: '待审批', clarify: '待补充信息', approved: '已批准', rejected: '已拒绝' }
const matchLabels = { same: '相同故障', different: '不同故障', uncertain: '不确定' }
const modeLabels = { merge: '合并事件', individual: '单独处理', clarify: '询问补充信息' }
const defaultCorrection = '同一服务和版本，5分钟内有2位不同报告人反馈相同故障，就合成一个事件并通知值班人'
let pendingRequest = null
const draftKey = `ticket-training-draft:${username.value}`
const hasDraft = ref(Boolean(localStorage.getItem(draftKey)))
watch([form, stage, sources], () => {
    if (page.value !== 'teach') return
    localStorage.setItem(draftKey, JSON.stringify({ form, stage: stage.value, sources: sources.value }))
    hasDraft.value = true
}, { deep: true })
function resumeDraft() {
    try {
        const draft = JSON.parse(localStorage.getItem(draftKey))
        Object.assign(form, draft.form)
        stage.value = draft.stage
        sources.value = draft.sources || []
        page.value = 'teach'
    } catch { error.value = '草案无法恢复，请重新录入。' }
}
const labels = { search: '查证资料', clarify: '询问补充信息', draft: '生成回复草稿', approve: '人工审批' }
const activeTickets = computed(() => selected.value ? workspace.tickets.filter(t => t.skill_id === selected.value.id) : workspace.tickets)
async function request(path, options = {}) {
    const response = await apiFetch('/api/ticket-training' + path, options)
    const data = await response.json().catch(() => ({}))
    if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : '请求失败，请重试')
    return data
}
function post(body) { return { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } }
async function run(action) {
    if (busy.value) return
    busy.value = true
    error.value = ''
    try {
        await action()
    } catch (e) {
        error.value = e.message || '操作失败'
    } finally {
        busy.value = false
    }
}
async function load() {
    const data = await request('/workspace')
    Object.assign(workspace, { skills: data.skills || [], tickets: data.tickets || [], notices: data.notices || [] })
    if (selected.value) selected.value = workspace.skills.find(s => s.id === selected.value.id) || selected.value
}
function choose(skill) {
    selected.value = skill
    ticket.service = skill.service
    ticket.version = skill.version
    ticket.text = ''
    correction.value = skill.correction || defaultCorrection
    page.value = skill.status === 'published' ? 'try' : 'review'
}
function newSkill() {
    Object.assign(form, { name: '', service: '', version: '', example: '', cause: '', reply: '', on_call: username.value, steps: ['search', 'draft'] })
    sources.value = []
    stage.value = 0
    page.value = 'teach'
}
async function readImage(event) {
    const file = event.target.files?.[0]
    if (!file) return
    await run(async () => {
        const body = new FormData()
        body.append('file', file)
        const data = await request('/read-image', { method: 'POST', body })
        form.example = [form.example, data.text].filter(Boolean).join('\n')
    })
    event.target.value = ''
}
async function lookup() {
    sources.value = []
    await run(async () => {
        const result = await request('/lookup', post({ service: form.service, version: form.version, text: form.example }))
        sources.value = result.sources || []
        if (!sources.value.length) error.value = '未找到对应服务和版本的资料。请核对版本，或继续记录你的示范。'
    })
}
function moveStep(i, direction) {
    const next = i + direction
    if (next < 0 || next >= form.steps.length || form.steps[i] === 'approve' || form.steps[next] === 'approve') return
    const steps = [...form.steps]
    ;[steps[i], steps[next]] = [steps[next], steps[i]]
    form.steps = steps
}
function toggleStep(step) {
    if (form.steps.includes(step)) form.steps = form.steps.filter(s => s !== step)
    else if (step !== 'approve' && form.steps.includes('approve')) form.steps.splice(form.steps.length - 1, 0, step)
    else form.steps.push(step)
}
async function save() {
    await run(async () => {
        const skill = await request('/skills', post({ ...form, sources: sources.value }))
        choose(skill)
        localStorage.removeItem(draftKey)
        hasDraft.value = false
        await load()
    })
}
async function publish() {
    await run(async () => {
        const skill = await request(`/skills/${selected.value.id}/publish`, post({ correction: correction.value }))
        choose(skill)
        await load()
    })
}
async function submitTicket() {
    const snapshot = JSON.stringify({ skill: selected.value.id, ...ticket })
    if (!pendingRequest || pendingRequest.snapshot !== snapshot) {
        const id = Array.from(crypto.getRandomValues(new Uint8Array(16)), n => n.toString(16).padStart(2, '0')).join('')
        pendingRequest = { snapshot, id }
    }
    await run(async () => {
        await request(`/skills/${selected.value.id}/tickets`, post({ ...ticket, request_id: pendingRequest.id }))
        pendingRequest = null
        ticket.text = ''
        await load()
    })
}
async function decide(item, approve) { await run(async () => { await request(`/tickets/${encodeURIComponent(item.id)}/decision`, post({ approve })); await load() }) }
onMounted(() => run(load))
</script>

<template>
    <main class="training">
        <header>
            <div>
                <button class="link" @click="emit('back')">← 返回聊天</button>
                <h1>工单教学</h1>
                <p>用一份示范教会处理方法，再让同事试单。</p>
            </div>
            <button class="secondary" @click="run(load)" :disabled="busy">刷新</button>
        </header>
        <nav>
            <button :class="{ active: page === 'skills' }" @click="page = 'skills'">技能与工单</button>
            <button :class="{ active: page === 'notices' }" @click="page = 'notices'">通知收件箱 {{ workspace.notices.length }}</button>
        </nav>
        <p v-if="error" class="error" role="alert">{{ error }}</p>
        <section v-if="page === 'skills'" class="panel">
            <div class="row">
                <div>
                    <h2>已教的技能</h2>
                    <p>草稿可继续确认，发布后可用于试单。</p>
                </div>
                <button @click="newSkill">＋ 教一个技能</button>
            </div>
            <p v-if="!workspace.skills.length" class="muted">还没有技能，从一份实际工单开始。</p>
            <button v-for="skill in workspace.skills" :key="skill.id" class="skill" @click="choose(skill)">
                <span>
                    <strong>{{ skill.name }}</strong>
                    <small>{{ skill.service }} · {{ skill.version }}</small>
                </span>
                <span>{{ skill.status === 'published' ? '已发布' : '草稿' }} →</span>
            </button>
            <p v-if="!workspace.tickets.length" class="muted">暂无试单。</p>
        </section>
        <section v-else-if="page === 'notices'" class="panel">
            <h2>通知收件箱</h2>
            <p v-if="!workspace.notices.length" class="muted">暂无通知。</p>
            <article v-for="notice in workspace.notices" :key="notice.id" class="ticket">{{ notice.message || notice.body }}
            </article>
        </section>
        <section v-else-if="page === 'teach'" class="panel">
            <p class="eyebrow">教学 · {{ stage + 1 }} / 3</p>
            <h2>{{ ['录入示范', '查证材料', '编辑处理方式'][stage] }}</h2>
            <template v-if="stage === 0">
                <label>技能名称
                    <input v-model="form.name" placeholder="例如：处理登录超时" />
                </label>
                <div class="columns">
                    <label>服务
                        <input v-model="form.service" />
                    </label>
                    <label>版本
                        <input v-model="form.version" />
                    </label>
                </div>
                <label>示范工单
                    <textarea v-model="form.example" rows="5" placeholder="粘贴问题和现象"></textarea>
                </label>
                <label>识别工单图片
                    <input type="file" accept="image/png,image/jpeg,image/webp" @change="readImage" :disabled="busy" />
                </label>
            </template>
            <template v-else-if="stage === 1">
                <p>根据示范查找可参考的资料，并确认原因。</p>
                <button class="secondary" @click="lookup" :disabled="busy">查证资料</button>
                <p v-if="!sources.length" class="muted">还没有查证结果。</p>
                <p v-for="source in sources" :key="source" class="source">{{ source }}</p>
                <label>示范中的原因
                    <textarea v-model="form.cause" rows="4"></textarea>
                </label>
            </template>
            <template v-else>
                <p>回复中可使用 {报修人}、{服务}、{版本}、{报错}，试单时会替换为工单内容。</p>
                <label>回复示范
                    <textarea v-model="form.reply" rows="5"></textarea>
                </label>
                <label>站内值班收件人（系统用户名）
                    <input v-model="form.on_call" />
                </label>
                <p>选择动作，再用箭头调整顺序。</p>
                <div class="step-options">
                    <button v-for="(label, key) in labels" :key="key" class="secondary" :class="{ chosen: form.steps.includes(key) }" @click="toggleStep(key)">{{ form.steps.includes(key) ? '✓ ' : '＋ ' }}{{ label }}</button>
                </div>
                <div v-for="(step, i) in form.steps" :key="step" class="step-row">
                    <span>{{ i + 1 }}. {{ labels[step] }}</span>
                    <span>
                        <button class="small" @click="moveStep(i, -1)" :disabled="i === 0 || step === 'approve'">↑</button>
                        <button class="small" @click="moveStep(i, 1)" :disabled="i === form.steps.length - 1 || form.steps[i + 1] === 'approve'">↓</button>
                    </span>
                </div>
            </template>
            <div class="actions">
                <button class="secondary" @click="stage ? stage-- : page = 'skills'">{{ stage ? '上一步' : '取消' }}</button>
                <button v-if="stage < 2" @click="stage++" :disabled="busy || (stage === 0 && (!form.name.trim() || !form.service.trim() || !form.version.trim() || !form.example.trim())) || (stage === 1 && !form.cause.trim())">下一步</button>
                <button v-else @click="save" :disabled="busy || !form.steps.length || !form.on_call.trim() || (form.steps.includes('draft') && !form.reply.trim())">保存并检查</button>
            </div>
        </section>
        <section v-else-if="page === 'review' && selected" class="panel">
            <p class="eyebrow">发布前确认</p>
            <h2>{{ selected.name }}</h2>
            <p>面对下面的反例，你希望何时合并、何时分别处理？</p>
            <blockquote>{{ selected.counterexample?.text || '暂无反例' }}
                <template v-if="selected.counterexample">
                    <br />服务：{{ selected.counterexample.service }} · 版本：{{ selected.counterexample.version }}
                    <br />时间窗口：{{ selected.counterexample.window_minutes }} 分钟 · 提交人数：{{ selected.counterexample.reporter_count }}
                </template>
            </blockquote>
            <label>用自然语言纠正边界
                <textarea v-model="correction" rows="4" placeholder="例如：版本不同或出现其他错误时先询问，不要合并"></textarea>
            </label>
            <div class="actions">
                <button class="secondary" @click="page = 'skills'">返回</button>
                <button @click="publish" :disabled="busy">确认并发布</button>
            </div>
        </section>
        <section v-else-if="page === 'try' && selected" class="panel">
            <p class="eyebrow">同事试单</p>
            <h2>{{ selected.name }}</h2>
            <p>填写一条新工单，查看匹配原因、处理动作和审批结果。</p>
            <div v-if="selected.rule" class="rule">
                <strong>已发布规则</strong>
                <p>处理方式：{{ modeLabels[selected.rule.mode] || selected.rule.mode }}。阈值为 {{ selected.rule.window_minutes }} 分钟内 {{ selected.rule.threshold }} 位不同报修人。{{ selected.rule.notify ? '合并后须经人工批准，才会通知值班账号。' : '此规则不发送站内通知。' }}</p>
                <p>纠正说明：{{ selected.correction }}</p>
            </div>
            <div class="columns">
                <label>服务
                    <input v-model="ticket.service" />
                </label>
                <label>版本
                    <input v-model="ticket.version" />
                </label>
            </div>
            <label>报修人标识（无需注册）
                <input v-model="ticket.reporter" />
            </label>
            <label>工单内容
                <textarea v-model="ticket.text" rows="5"></textarea>
            </label>
            <div class="actions">
                <button class="secondary" @click="page = 'skills'">返回</button>
                <button @click="submitTicket" :disabled="busy || !ticket.text">提交试单</button>
            </div>
            <p v-if="!activeTickets.length" class="muted">暂无试单。</p>
        </section>
        <section v-if="page === 'skills' || page === 'try'" class="panel records">
            <h2>工单处理记录</h2>
            <article v-for="item in (page === 'skills' ? workspace.tickets : activeTickets)" :key="item.id" class="ticket">
                <strong>{{ statusLabels[item.status] || item.status }}</strong>
                <p>{{ item.reporter }} · {{ item.service }} {{ item.version }}</p>
                <p>{{ item.text }}</p>
                <p v-if="item.match !== undefined">匹配：{{ matchLabels[item.match] || item.match }}</p>
                <p v-if="item.reason">{{ item.reason }}</p>
                <p v-if="item.cause">原因：{{ item.cause }}</p>
                <p v-if="item.evidence">依据：{{ item.evidence }}</p>
                <p v-if="item.question">追问：{{ item.question }}</p>
                <p v-if="item.reply">回复：{{ item.reply }}</p>
                <p v-if="item.event_id">关联事件：{{ item.event_id }}</p>
                <p v-for="(result, index) in item.step_results || []" :key="index">{{ labels[result.action] || result.action }}：{{ result.detail }}</p>
                <p v-if="!item.step_results?.length && item.steps?.length">动作：{{ item.steps.map(step => labels[step] || step).join(' → ') }}</p>
                <p v-for="source in item.sources || []" :key="source" class="source">{{ source }}</p>
                <div v-if="item.status === 'pending_approval'" class="actions">
                    <button @click="decide(item, true)" :disabled="busy">批准</button>
                    <button class="secondary" @click="decide(item, false)" :disabled="busy">拒绝</button>
                </div>
            </article>
        </section>
    </main>
</template>

<style scoped>
.training {
    flex:1;
    min-width:0;
    height:100vh;
    overflow:auto;
    background:#f7f8fb;
    color:#273247;
    padding:32px max(24px,calc((100% - 900px)/2));
    box-sizing:border-box;
    font-size:14px
}
header,.row {
    display:flex;
    justify-content:space-between;
    align-items:center;
    gap:16px
}
h1 {
    font-size:25px;
    margin:12px 0 4px
}
h2 {
    font-size:18px;
    margin:0 0 12px
}
p {
    color:#697589;
    line-height:1.6
}
.link {
    padding:0;
    background:none;
    color:#596b86
}
nav {
    display:flex;
    gap:24px;
    border-bottom:1px solid #dfe5ee;
    margin:28px 0 20px
}
nav button {
    border-radius:0;
    padding:10px 0;
    background:none;
    color:#758195
}
nav button.active {
    color:#4568dc;
    border-bottom:2px solid #4568dc
}
.panel {
    background:white;
    border:1px solid #e5eaf2;
    border-radius:12px;
    padding:26px;
    box-shadow:0 3px 16px #253b6010
}
.panel p {
    margin:8px 0 16px
}
button {
    border:0;
    border-radius:7px;
    background:#526fd9;
    color:white;
    padding:10px 16px;
    cursor:pointer;
    font:inherit
}
button:disabled {
    opacity:.5;
    cursor:not-allowed
}
.secondary {
    background:#edf1f8;
    color:#445575
}
.skill {
    width:100%;
    display:flex;
    justify-content:space-between;
    align-items:center;
    text-align:left;
    background:#f8faff;
    color:#344159;
    margin:8px 0;
    padding:15px
}
.skill small {
    display:block;
    color:#8b96a7;
    margin-top:5px
}
.muted {
    color:#99a4b2
}
.section-title {
    margin-top:32px
}
.ticket {
    border:1px solid #e6ebf2;
    border-radius:8px;
    padding:16px;
    margin:12px 0;
    overflow-wrap:anywhere
}
.ticket p {
    margin:7px 0
}
.source {
    font-size:13px;
    padding:10px;
    background:#f5f7fb;
    border-radius:6px;
    white-space:pre-wrap;
    overflow-wrap:anywhere
}
.error {
    padding:12px;
    background:#fff1f1;
    color:#a33;
    border-radius:8px
}
.eyebrow {
    color:#526fd9;
    font-weight:600;
    font-size:12px
}
.columns {
    display:grid;
    grid-template-columns:1fr 1fr;
    gap:16px
}
label {
    display:block;
    font-weight:600;
    margin:18px 0;
    color:#44516a
}
input,textarea {
    display:block;
    width:100%;
    box-sizing:border-box;
    border:1px solid #dce2ec;
    border-radius:7px;
    padding:10px;
    margin-top:7px;
    font:inherit;
    color:#273247;
    background:white
}
textarea {
    resize:vertical
}
.actions {
    display:flex;
    gap:10px;
    margin-top:22px
}
.step-options {
    display:flex;
    gap:8px;
    flex-wrap:wrap
}
.chosen {
    background:#e4ebff;
    color:#3657c5
}
.step-row {
    display:flex;
    justify-content:space-between;
    align-items:center;
    border-bottom:1px solid #edf0f5;
    padding:8px 0
}
.small {
    background:#f1f4f9;
    color:#56647a;
    padding:5px 10px;
    margin-left:5px
}
blockquote {
    margin:16px 0;
    padding:16px;
    background:#f6f8fc;
    border-left:3px solid #8ca2eb;
    white-space:pre-wrap
}
@media(max-width:700px) {
    .training {
        padding:20px 16px
    }
    .panel {
        padding:20px
    }
    .columns {
        grid-template-columns:1fr
    }
    .row {
        align-items:flex-start
    }
    .row button {
        white-space:nowrap
    }
}
</style>
