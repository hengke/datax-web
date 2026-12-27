<template>
  <div class="app-container">
    <div class="filter-container">
      <el-input v-model="listQuery.jobDesc" placeholder="任务名称" style="width: 200px;" class="filter-item" />
      <el-select v-model="projectIds" multiple placeholder="所属项目" class="filter-item">
        <el-option v-for="item in jobProjectList" :key="item.id" :label="item.name" :value="item.id" />
      </el-select>
      <el-select v-model="listQuery.glueType" placeholder="任务类型" style="width: 200px" class="filter-item">
        <el-option v-for="item in glueTypes" :key="item.value" :label="item.label" :value="item.value" />
      </el-select>
      <el-button v-waves class="filter-item" type="primary" icon="el-icon-search" @click="fetchData">
        搜索
      </el-button>
      <el-button class="filter-item" style="margin-left: 10px;" type="primary" icon="el-icon-edit" @click="handleCreate">
        添加
      </el-button>
    </div>
    <div style="padding: 0 0 10px 0;">
      <el-button size="small" :icon="expandAll ? 'el-icon-s-fold' : 'el-icon-s-unfold'" @click="toggleExpandAll">
        展开/折叠
      </el-button>
      <span v-if="degradedMode" style="color: #e6a23c; margin-left: 10px; font-size: 13px;">（辅助数据不可用，已降级为平铺列表）</span>
    </div>
    <el-table
      ref="jobTable"
      :key="tableVersion"
      v-loading="listLoading"
      :data="displayList"
      class="job-tree-table"
      element-loading-text="Loading"
      border
      fit
      highlight-current-row
      style="width: 100%"
      size="medium"
      row-key="_rowKey"
      :indent="0"
      :default-expand-all="expandAll"
      :default-sort="defaultSort"
      :tree-props="{ children: 'children', hasChildren: 'hasChildren' }"
      @expand-change="handleExpandChange"
      @sort-change="handleSortChange"
    >
      <el-table-column
        prop="id"
        align="center"
        label="ID"
        width="96"
        sortable="custom"
        :sort-orders="['ascending', 'descending', null]"
      >
        <template slot-scope="scope">{{ scope.row.id }}</template>
      </el-table-column>
      <el-table-column
        prop="jobDesc"
        label="任务名称"
        align="left"
        min-width="330"
        show-overflow-tooltip
        sortable="custom"
        :sort-orders="['ascending', 'descending', null]"
      >
        <template slot-scope="scope">
          <span :style="{ paddingLeft: Math.max(0, (scope.row._level || 1) - 1) * 24 + 'px' }"><span v-if="scope.row.children && scope.row.children.length" class="job-tree-toggle" :class="{ 'is-expanded': expandedKeys[scope.row._rowKey] }" @click.stop="toggleTreeNode(scope.row)"><i class="el-icon-arrow-right" /></span><span v-else class="job-tree-toggle-placeholder" />{{ scope.row._invalid ? '#' + scope.row.id + '（已失效）' : scope.row.jobDesc }}</span>
        </template>
      </el-table-column>
      <el-table-column
        prop="projectName"
        label="所属项目"
        align="center"
        width="110"
        show-overflow-tooltip
        class-name="job-tree-nowrap"
        sortable="custom"
        :sort-orders="['ascending', 'descending', null]"
      >
        <template slot-scope="scope">{{ scope.row.projectName || '—' }}</template>
      </el-table-column>
      <el-table-column label="Cron" align="center" width="96" class-name="job-tree-cron">
        <template slot-scope="scope">
          <span :title="scope.row.jobCron">{{ scope.row.jobCron }}</span>
        </template>
      </el-table-column>
      <el-table-column label="路由策略" align="center" width="108" show-overflow-tooltip class-name="job-tree-nowrap">
        <template slot-scope="scope">{{ labelOf(routeStrategyMap, scope.row.executorRouteStrategy) }}</template>
      </el-table-column>
      <el-table-column label="状态" align="center" width="140">
        <template slot-scope="scope">
          <el-switch
            v-model="scope.row.triggerStatus"
            :disabled="isReadonlyRow(scope.row)"
            active-color="#00A854"
            active-text="启动"
            :active-value="1"
            inactive-color="#F04134"
            inactive-text="停止"
            :inactive-value="0"
            @change="changeSwitch(scope.row)"
          />
        </template>
      </el-table-column>
      <el-table-column label="注册节点" align="center" width="96" class-name="job-tree-nowrap" show-overflow-tooltip>
        <template slot-scope="scope">
          <el-popover
            placement="bottom"
            width="500"
            @show="loadById(scope.row)"
          >
            <el-table :data="registerNode">
              <el-table-column width="150" property="title" label="执行器名称" />
              <el-table-column width="150" property="appName" label="appName" />
              <el-table-column width="150" property="registryList" label="机器地址" />
            </el-table>
            <el-button slot="reference" size="small" :disabled="isReadonlyRow(scope.row)">查看</el-button>
          </el-popover>
        </template>
      </el-table-column>
      <el-table-column label="下次触发时间" align="center" width="120" class-name="job-tree-nowrap" show-overflow-tooltip>
        <template slot-scope="scope">
          <el-popover
            placement="bottom"
            width="300"
            @show="nextTriggerTime(scope.row)"
          >
            <h5 v-html="triggerNextTimes" />
            <el-button slot="reference" size="small" :disabled="isReadonlyRow(scope.row)">查看</el-button>
          </el-popover>
        </template>
      </el-table-column>
      <el-table-column label="执行状态" align="center" width="76" show-overflow-tooltip class-name="job-tree-nowrap">
        <template slot-scope="scope">{{ labelOf(statusMap, scope.row.lastHandleCode) }}</template>
      </el-table-column>
      <el-table-column label="操作" align="center" fixed="right" width="190" class-name="job-tree-actions">
        <template slot-scope="{row}">
          <span v-if="isReadonlyRow(row)">只读</span>
          <span v-else class="job-actions">
            <el-button type="text" size="mini" @click="handlerExecute(row)">执行</el-button>
            <el-button type="text" size="mini" @click="handlerViewLog(row)">日志</el-button>
            <el-button type="text" size="mini" @click="handlerAdd(row)">添加</el-button>
            <el-button type="text" size="mini" @click="handlerUpdate(row)">编辑</el-button>
            <el-button type="text" size="mini" class="job-action-danger" @click="handlerDelete(row)">删除</el-button>
          </span>
        </template>
      </el-table-column>
    </el-table>
    <pagination v-show="total>0" :total="total" :page.sync="listQuery.current" :limit.sync="listQuery.size" @pagination="fetchData" />

    <el-dialog :title="textMap[dialogStatus]" :visible.sync="dialogFormVisible" width="1000px" :before-close="handleClose">
      <el-form ref="dataForm" :rules="rules" :model="temp" label-position="left" label-width="110px">
        <el-row :gutter="20">
          <el-col :span="12">
            <el-form-item label="执行器" prop="jobGroup">
              <el-select v-model="temp.jobGroup" placeholder="请选择执行器">
                <el-option v-for="item in executorList" :key="item.id" :label="item.title" :value="item.id" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="任务名称" prop="jobDesc">
              <el-input v-model="temp.jobDesc" size="medium" placeholder="请输入任务描述" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-row :gutter="20">
          <el-col :span="12">
            <el-form-item label="路由策略" prop="executorRouteStrategy">
              <el-select v-model="temp.executorRouteStrategy" placeholder="请选择路由策略">
                <el-option v-for="item in routeStrategies" :key="item.value" :label="item.label" :value="item.value" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-dialog
              title="提示"
              :visible.sync="showCronBox"
              width="60%"
              append-to-body
            >
              <cron v-model="temp.jobCron" />
              <span slot="footer" class="dialog-footer">
                <el-button @click="showCronBox = false;">关闭</el-button>
                <el-button type="primary" @click="showCronBox = false">确 定</el-button>
              </span>
            </el-dialog>
            <el-form-item label="Cron" prop="jobCron">
              <el-input v-model="temp.jobCron" auto-complete="off" placeholder="请输入Cron表达式">
                <el-button v-if="!showCronBox" slot="append" icon="el-icon-turn-off" title="打开图形配置" @click="showCronBox = true" />
                <el-button v-else slot="append" icon="el-icon-open" title="关闭图形配置" @click="showCronBox = false" />
              </el-input>
            </el-form-item>
          </el-col>
        </el-row>
        <el-row :gutter="20">
          <el-col :span="12">
            <el-form-item label="阻塞处理" prop="executorBlockStrategy">
              <el-select v-model="temp.executorBlockStrategy" placeholder="请选择阻塞处理策略">
                <el-option v-for="item in blockStrategies" :key="item.value" :label="item.label" :value="item.value" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="报警邮件">
              <el-input v-model="temp.alarmEmail" placeholder="请输入报警邮件，多个用逗号分隔" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-row :gutter="20">
          <el-col :span="12">
            <el-form-item label="任务类型" prop="glueType">
              <el-select v-model="temp.glueType" placeholder="任务脚本类型">
                <el-option v-for="item in glueTypes" :key="item.value" :label="item.label" :value="item.value" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="失败重试次数">
              <el-input-number v-model="temp.executorFailRetryCount" :min="0" :max="20" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-row :gutter="20">
          <el-col :span="12">
            <el-form-item label="所属项目" prop="projectId">
              <el-select v-model="temp.projectId" placeholder="所属项目" class="filter-item">
                <el-option v-for="item in jobProjectList" :key="item.id" :label="item.name" :value="item.id" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="超时时间(分钟)">
              <el-input-number v-model="temp.executorTimeout" :min="0" :max="120" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-row :gutter="20">
          <el-col :span="12">
            <el-form-item label="父任务">
              <el-select v-model="temp.parentJobIds" multiple filterable placeholder="父任务">
                <el-option
                  v-for="item in parentJobOptions"
                  :key="item.id"
                  :label="'#' + item.id + ' ' + (item.jobDesc || '')"
                  :value="item.id"
                />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="12" />
        </el-row>
        <el-row v-if="temp.glueType==='BEAN'" :gutter="20">
          <el-col :span="12">
            <el-form-item label="辅助参数" prop="incrementType">
              <el-select v-model="temp.incrementType" placeholder="请选择参数类型" value="">
                <el-option v-for="item in incrementTypes" :key="item.value" :label="item.label" :value="item.value" />
              </el-select>
            </el-form-item>
          </el-col>
        </el-row>
        <el-row v-if="temp.glueType==='BEAN' && temp.incrementType === 1" :gutter="20">
          <el-col :span="12">
            <el-form-item label="增量主键开始ID" prop="incStartId">
              <el-input v-model="temp.incStartId" placeholder="首次增量使用" style="width: 56%" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="ID增量参数" prop="replaceParam">
              <el-input v-model="temp.replaceParam" placeholder="-DstartId='%s' -DendId='%s'" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="reader数据源" prop="datasourceId">
              <el-select v-model="temp.datasourceId" placeholder="reader数据源" class="filter-item">
                <el-option v-for="item in dataSourceList" :key="item.id" :label="item.datasourceName" :value="item.id" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="7">
            <el-form-item label="reader表" prop="readerTable">
              <el-input v-model="temp.readerTable" placeholder="读表的表名" />
            </el-form-item>
          </el-col>
          <el-col :span="5">
            <el-form-item label="主键" label-width="40px" prop="primaryKey">
              <el-input v-model="temp.primaryKey" placeholder="请填写主键字段名" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-row v-if="temp.glueType==='BEAN' && temp.incrementType === 2" :gutter="20">
          <el-col :span="12">
            <el-form-item label="增量开始时间" prop="incStartTime">
              <el-date-picker
                v-model="temp.incStartTime"
                type="datetime"
                placeholder="首次增量使用"
                format="yyyy-MM-dd HH:mm:ss"
                style="width: 57%"
              />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="增量时间字段" prop="replaceParam">
              <el-input v-model="temp.replaceParam" placeholder="-DlastTime='%s' -DcurrentTime='%s'" />
            </el-form-item>
          </el-col>
          <el-col :span="12">
            <el-form-item label="增量时间格式" prop="replaceParamType">
              <el-select v-model="temp.replaceParamType" placeholder="请选择增量时间格式" @change="incStartTimeFormat">
                <el-option v-for="item in replaceFormatTypes" :key="item.value" :label="item.label" :value="item.value" />
              </el-select>
            </el-form-item>
          </el-col>

        </el-row>
        <el-row v-if="temp.glueType==='BEAN' && temp.incrementType === 3" :gutter="20">
          <el-col :span="12">
            <el-form-item label="分区字段" prop="partitionField">
              <el-input v-model="partitionField" placeholder="请输入分区字段" style="width: 56%" />
            </el-form-item>
          </el-col>
          <el-col :span="7">
            <el-form-item label="分区时间">
              <el-select v-model="timeFormatType" placeholder="分区时间格式">
                <el-option v-for="item in timeFormatTypes" :key="item.value" :label="item.label" :value="item.value" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :span="5">
            <el-input-number v-model="timeOffset" :min="-20" :max="0" style="width: 65%" />
          </el-col>
        </el-row>
        <el-row v-if="temp.glueType==='BEAN'" :gutter="20">
          <el-col :span="24">
            <el-form-item label="JVM启动参数">
              <el-input v-model="temp.jvmParam" placeholder="-Xms1024m -Xmx1024m -XX:+HeapDumpOnOutOfMemoryError" />
            </el-form-item>
          </el-col>
        </el-row>
      </el-form>
      <json-editor v-if="temp.glueType==='BEAN'" ref="jsonEditor" v-model="jobJson" />
      <shell-editor v-if="temp.glueType==='GLUE_SHELL'" ref="shellEditor" v-model="glueSource" />
      <div v-if="temp.glueType==='GLUE_PYTHON'" class="venv-toolbar">
        <el-form-item label="Python 虚拟环境" label-width="140px">
          <el-select v-model="selectedVenv" placeholder="系统 Python（默认）" clearable style="width: 280px" @change="onVenvChange">
            <el-option label="系统 Python（仅标准库）" value="" />
            <el-option
              v-if="selectedVenv && !venvList.some(v => v.name === selectedVenv)"
              :label="selectedVenv + '（不存在，请先创建）'"
              :value="selectedVenv"
              disabled
            />
            <el-option
              v-for="item in venvList"
              :key="item.name"
              :label="item.name + '（' + formatSize(item.sizeBytes) + (item.inUse ? '，使用中' : '，未使用') + '）'"
              :value="item.name"
            />
          </el-select>
          <el-button type="text" icon="el-icon-setting" style="margin-left: 10px" @click="openVenvManager">
            管理虚拟环境
          </el-button>
          <div class="venv-hint">选择后自动在脚本首行写入 <code># venv: &lt;名称&gt;</code>；未选择时使用系统 Python（仅标准库）。</div>
        </el-form-item>
      </div>
      <python-editor v-if="temp.glueType==='GLUE_PYTHON'" ref="pythonEditor" v-model="glueSource" />
      <powershell-editor v-if="temp.glueType==='GLUE_POWERSHELL'" ref="powershellEditor" v-model="glueSource" />
      <div slot="footer" class="dialog-footer">
        <el-button @click="dialogFormVisible = false">
          取消
        </el-button>
        <el-button type="primary" :loading="submitting" @click="dialogStatus==='create'?createData():updateData()">
          确定
        </el-button>
      </div>
    </el-dialog>
    <el-dialog title="Python 虚拟环境管理" :visible.sync="venvDialogVisible" width="680px">
      <el-alert
        type="info"
        :closable="false"
        show-icon
        title="venv 位于 executor 共享卷 /data/venvs；创建与安装依赖请在 executor 容器内执行 venv-manager（见 docker/README.md）。"
      />
      <el-table :data="venvList" v-loading="venvLoading" style="margin-top: 12px">
        <el-table-column prop="name" label="名称" />
        <el-table-column label="大小" width="110">
          <template slot-scope="scope">{{ formatSize(scope.row.sizeBytes) }}</template>
        </el-table-column>
        <el-table-column label="任务引用" width="160">
          <template slot-scope="scope">
            {{ scope.row.usedByJobIds && scope.row.usedByJobIds.length ? scope.row.usedByJobIds.join(', ') : '未使用' }}
          </template>
        </el-table-column>
        <el-table-column label="操作" width="90">
          <template slot-scope="scope">
            <el-button type="text" size="mini" :disabled="scope.row.inUse" @click="deleteVenv(scope.row)">
              删除
            </el-button>
          </template>
        </el-table-column>
      </el-table>
      <div slot="footer" class="dialog-footer">
        <el-button @click="loadVenvs">刷新</el-button>
        <el-button type="primary" @click="venvDialogVisible = false">关闭</el-button>
      </div>
    </el-dialog>
  </div>
</template>

<script>
import * as executor from '@/api/datax-executor'
import * as job from '@/api/datax-job-info'
import * as venvApi from '@/api/datax-venv'
import waves from '@/directive/waves' // waves directive
import Cron from '@/components/Cron'
import Pagination from '@/components/Pagination' // secondary package based on el-pagination
import JsonEditor from '@/components/JsonEditor'
import ShellEditor from '@/components/ShellEditor'
import PythonEditor from '@/components/PythonEditor'
import PowershellEditor from '@/components/PowershellEditor'
import * as datasourceApi from '@/api/datax-jdbcDatasource'
import * as jobProjectApi from '@/api/datax-job-project'
import { isJSON } from '@/utils/validate'
import {
  appendChildId,
  buildTreeData,
  buildFlatRows,
  buildParentIndex,
  collectExpandableRowKeys,
  collectDescendantIds,
  diffParentIds,
  isReadonlyRow,
  parseChildIds,
  removeChildId,
  resolveParentIds,
  sanitizeJobPayload,
  toMap
} from '@/utils/jobTree'

export default {
  name: 'JobInfo',
  components: { Pagination, JsonEditor, ShellEditor, PythonEditor, PowershellEditor, Cron },
  directives: { waves },
  filters: {
    statusFilter(status) {
      const statusMap = {
        published: 'success',
        draft: 'gray',
        deleted: 'danger'
      }
      return statusMap[status]
    }
  },
  data() {
    const validateIncParam = (rule, value, callback) => {
      if (!value) {
        callback(new Error('Increment parameters is required'))
      }
      callback()
    }
    const validatePartitionParam = (rule, value, callback) => {
      if (!this.partitionField) {
        callback(new Error('Partition parameters is required'))
      }
      callback()
    }
    return {
      projectIds: '',
      baseTreeData: [],
      listLoading: true,
      total: 0,
      listQuery: {
        current: 1,
        size: 10,
        jobGroup: 0,
        projectIds: '',
        triggerStatus: -1,
        jobDesc: '',
        glueType: '',
        // 服务端全量排序：默认按 ID 升序，排序对全部任务生效而非仅当前页
        sortField: 'id',
        sortOrder: 'asc'
      },
      // 通过 :key 重挂载 el-table 让 default-expand-all 确定生效（初始折叠，仅显示顶层行）
      expandAll: false,
      expandedKeys: {},
      tableVersion: 0,
      defaultSort: { prop: 'id', order: 'ascending' },
      parentIdsOf: new Map(),
      degradedMode: false,
      showCronBox: false,
      dialogPluginVisible: false,
      pluginData: [],
      dialogFormVisible: false,
      dialogStatus: '',
      textMap: {
        update: 'Edit',
        create: 'Create'
      },
      rules: {
        jobGroup: [{ required: true, message: 'jobGroup is required', trigger: 'change' }],
        executorRouteStrategy: [{ required: true, message: 'executorRouteStrategy is required', trigger: 'change' }],
        executorBlockStrategy: [{ required: true, message: 'executorBlockStrategy is required', trigger: 'change' }],
        glueType: [{ required: true, message: 'jobType is required', trigger: 'change' }],
        projectId: [{ required: true, message: 'projectId is required', trigger: 'change' }],
        jobDesc: [{ required: true, message: 'jobDesc is required', trigger: 'blur' }],
        jobProject: [{ required: true, message: 'jobProject is required', trigger: 'blur' }],
        jobCron: [{ required: true, message: 'jobCron is required', trigger: 'blur' }],
        incStartId: [{ trigger: 'blur', validator: validateIncParam }],
        replaceParam: [{ trigger: 'blur', validator: validateIncParam }],
        primaryKey: [{ trigger: 'blur', validator: validateIncParam }],
        incStartTime: [{ trigger: 'change', validator: validateIncParam }],
        replaceParamType: [{ trigger: 'change', validator: validateIncParam }],
        partitionField: [{ trigger: 'blur', validator: validatePartitionParam }],
        datasourceId: [{ trigger: 'blur', validator: validateIncParam }],
        readerTable: [{ trigger: 'blur', validator: validateIncParam }]
      },
      temp: {
        id: undefined,
        jobGroup: '',
        jobCron: '',
        jobDesc: '',
        executorRouteStrategy: '',
        executorBlockStrategy: '',
        childJobId: '',
        executorFailRetryCount: '',
        alarmEmail: '',
        executorTimeout: '',
        userId: 0,
        jobConfigId: '',
        executorHandler: '',
        glueType: '',
        glueSource: '',
        jobJson: '',
        executorParam: '',
        replaceParam: '',
        replaceParamType: 'Timestamp',
        jvmParam: '',
        incStartTime: '',
        partitionInfo: '',
        incrementType: 0,
        incStartId: '',
        primaryKey: '',
        projectId: '',
        datasourceId: '',
        readerTable: '',
        // 仅前端表单使用：父任务 ID 集合，提交前会被删除，不发给后端
        parentJobIds: []
      },
      // 编辑回显时的父任务 ID 快照，用于提交时做父任务差异同步
      originalParentIds: [],
      // 提交中标记：防止表单双击/重复点击触发多轮请求
      submitting: false,
      // 编辑时被禁止选为父任务的 ID（自身后代，避免互为父子）
      blockedParentIds: [],
      resetTemp() {
        this.temp = this.$options.data().temp
        this.originalParentIds = []
        this.blockedParentIds = []
        this.jobJson = ''
        this.glueSource = ''
        this.timeOffset = 0
        this.timeFormatType = 'yyyy-MM-dd'
        this.partitionField = ''
      },
      executorList: [],
      jobIdList: [],
      allJobIdList: [],
      jobProjectList: [],
      dataSourceList: [],
      blockStrategies: [
        { value: 'SERIAL_EXECUTION', label: '单机串行' },
        { value: 'DISCARD_LATER', label: '丢弃后续调度' },
        { value: 'COVER_EARLY', label: '覆盖之前调度' }
      ],
      routeStrategies: [
        { value: 'FIRST', label: '第一个' },
        { value: 'LAST', label: '最后一个' },
        { value: 'ROUND', label: '轮询' },
        { value: 'RANDOM', label: '随机' },
        { value: 'CONSISTENT_HASH', label: '一致性HASH' },
        { value: 'LEAST_FREQUENTLY_USED', label: '最不经常使用' },
        { value: 'LEAST_RECENTLY_USED', label: '最近最久未使用' },
        { value: 'FAILOVER', label: '故障转移' },
        { value: 'BUSYOVER', label: '忙碌转移' }
        // { value: 'SHARDING_BROADCAST', label: '分片广播' }
      ],
      venvList: [],
      venvLoading: false,
      venvDialogVisible: false,
      selectedVenv: '',
      glueTypes: [
        { value: 'BEAN', label: 'DataX任务' },
        { value: 'GLUE_SHELL', label: 'Shell任务' },
        { value: 'GLUE_PYTHON', label: 'Python任务' },
        { value: 'GLUE_POWERSHELL', label: 'PowerShell任务' }
      ],
      incrementTypes: [
        { value: 0, label: '无' },
        { value: 1, label: '主键自增' },
        { value: 2, label: '时间自增' },
        { value: 3, label: 'HIVE分区' }
      ],
      triggerNextTimes: '',
      registerNode: [],
      jobJson: '',
      glueSource: '',
      timeOffset: 0,
      timeFormatType: 'yyyy-MM-dd',
      partitionField: '',
      timeFormatTypes: [
        { value: 'yyyy-MM-dd', label: 'yyyy-MM-dd' },
        { value: 'yyyyMMdd', label: 'yyyyMMdd' },
        { value: 'yyyy/MM/dd', label: 'yyyy/MM/dd' }
      ],
      replaceFormatTypes: [
        { value: 'yyyy/MM/dd', label: 'yyyy/MM/dd' },
        { value: 'yyyy-MM-dd', label: 'yyyy-MM-dd' },
        { value: 'HH:mm:ss', label: 'HH:mm:ss' },
        { value: 'yyyy/MM/dd HH:mm:ss', label: 'yyyy/MM/dd HH:mm:ss' },
        { value: 'yyyy-MM-dd HH:mm:ss', label: 'yyyy-MM-dd HH:mm:ss' },
        { value: 'Timestamp', label: '时间戳' }
      ],
      statusList: [
        { value: 500, label: '失败' },
        { value: 502, label: '失败(超时)' },
        { value: 200, label: '成功' },
        { value: 0, label: '无' }
      ]
    }
  },
  computed: {
    routeStrategyMap() {
      return toMap(this.routeStrategies, 'value')
    },
    statusMap() {
      return toMap(this.statusList, 'value')
    },
    projectMap() {
      return toMap(this.jobProjectList, 'id')
    },
    /** 弹窗「父任务」候选项：全量任务中排除当前任务自身及其后代（避免互为父子）。 */
    parentJobOptions() {
      const list = this.allJobIdList && this.allJobIdList.length > 0 ? this.allJobIdList : this.jobIdList
      const selfId = this.temp && this.temp.id !== undefined && this.temp.id !== null ? Number(this.temp.id) : null
      const blocked = new Set((this.blockedParentIds || []).map(id => Number(id)))
      return (list || []).filter(item =>
        item && Number(item.id) !== selfId && !blocked.has(Number(item.id))
      )
    },
    /** 展示树本身即按服务端排序结果组装，前端不再做本地重排。 */
    displayList() {
      return this.baseTreeData
    }
  },
  created() {
    this.fetchData()
    this.getExecutor()
    this.getDataSourceList()
    this.loadVenvs()
  },

  methods: {
    isReadonlyRow,
    /**
     * 取字典项的展示 label：map 的键可能为 number 或 string，双键兜底匹配。
     * @param {Map} map toMap 生成的字典索引
     * @param {string|number} key 行上的字典值
     * @returns {string} 匹配不到时返回占位符
     */
    labelOf(map, key) {
      if (!map || key === undefined || key === null || key === '') {
        return '—'
      }
      const item = map.get(key) || map.get(Number(key)) || map.get(String(key))
      return (item && item.label) || '—'
    },
    /**
     * 「展开/折叠」全部父任务：递增 tableVersion 触发 el-table 重挂载，
     * 由 default-expand-all 确定生效，规避 Element-UI 2.15 tree store 只置 true 不还原 false 的问题。
     */
    toggleExpandAll() {
      this.expandAll = !this.expandAll
      this.syncExpandedKeys()
      this.tableVersion += 1
    },
    /** 表格展开态变化时同步任务名称列自定义箭头方向。 */
    handleExpandChange(row, expandedRows) {
      const keys = {}
      ;(expandedRows || []).forEach(item => {
        if (item && item._rowKey) {
          keys[item._rowKey] = true
        }
      })
      this.expandedKeys = keys
    },
    /** 点击任务名称前的箭头切换该行展开/折叠（复用 el-table 官方 API）。 */
    toggleTreeNode(row) {
      if (this.$refs.jobTable) {
        this.$refs.jobTable.toggleRowExpansion(row)
      }
    },
    /** 重挂载或换页后按 expandAll 重建箭头展开态。 */
    syncExpandedKeys() {
      const keys = {}
      if (this.expandAll) {
        collectExpandableRowKeys(this.displayList).forEach(key => {
          keys[key] = true
        })
      }
      this.expandedKeys = keys
    },
    /**
     * 服务端排序：写入 listQuery 后回到第一页重新拉取，排序对全部任务生效。
     * 同步 defaultSort 以便表格重挂载后排序箭头保持一致。
     */
    handleSortChange({ prop, order }) {
      const sortFieldMap = {
        id: 'id',
        jobDesc: 'jobDesc',
        projectName: 'projectName'
      }
      if (!order || !sortFieldMap[prop]) {
        this.listQuery.sortField = 'id'
        this.listQuery.sortOrder = 'asc'
        this.defaultSort = { prop: 'id', order: 'ascending' }
        // el-table 无 defaultSort 的 watcher，重挂载一次以把排序箭头复位到 ID 升序
        this.tableVersion += 1
      } else {
        this.listQuery.sortField = sortFieldMap[prop]
        this.listQuery.sortOrder = order === 'descending' ? 'desc' : 'asc'
        this.defaultSort = { prop: prop, order: order }
      }
      this.listQuery.current = 1
      this.fetchData()
    },
    handleClose(done) {
      this.$confirm('确认关闭？')
        .then(_ => {
          done()
        })
        .catch(_ => {})
    },
    getExecutor() {
      job.getExecutorList().then(response => {
        const { content } = response
        this.executorList = content || []
      }).catch(() => {
        this.executorList = []
      })
    },
    getDataSourceList() {
      datasourceApi.getDataSourceList().then(response => {
        this.dataSourceList = response || []
      }).catch(() => {
        this.dataSourceList = []
      })
    },
    fetchData() {
      this.listLoading = true
      if (this.projectIds) {
        this.listQuery.projectIds = this.projectIds.toString()
      }
      // 辅助接口失败时降级为纯分页平铺列表，不阻断主列表
      return Promise.all([
        job.getList(this.listQuery),
        job.getJobIdList().catch(() => null),
        jobProjectApi.getJobProjectList().catch(() => null)
      ]).then(([pageResponse, allResponse, projectList]) => {
        const content = (pageResponse && pageResponse.content) || {}
        this.total = content.recordsTotal || 0
        const allJobs = allResponse && Array.isArray(allResponse.content) ? allResponse.content : null
        const projects = Array.isArray(projectList) ? projectList : null
        this.degradedMode = !allJobs || !projects
        this.jobIdList = allJobs || []
        this.allJobIdList = this.jobIdList
        this.jobProjectList = projects || []
        this.parentIdsOf = buildParentIndex(this.jobIdList)
        const pageRows = Array.isArray(content.data) ? content.data : []
        this.baseTreeData = this.degradedMode
          ? buildFlatRows(pageRows, {
            projectMap: this.projectMap,
            parentIdsOf: this.parentIdsOf
          })
          : buildTreeData(pageRows, {
            allJobs: this.jobIdList,
            projectMap: this.projectMap,
            parentIdsOf: this.parentIdsOf
          })
        this.syncExpandedKeys()
        this.listLoading = false
      }).catch(() => {
        this.listLoading = false
      })
    },
    incStartTimeFormat(vData) {
    },
    loadVenvs() {
      this.venvLoading = true
      return venvApi.getVenvList().then(response => {
        this.venvList = (response && response.content) || []
        return this.venvList
      }).catch(() => {
        this.venvList = []
        return []
      }).finally(() => {
        this.venvLoading = false
      })
    },
    parseVenvDirective(source) {
      const first = String(source || '').split(/\r?\n/)[0].replace(/^\uFEFF/, '')
      const m = first.match(/^\s*#\s*venv\s*[:=]\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*$/i)
      return m ? m[1] : ''
    },
    syncVenvSelection() {
      this.selectedVenv = this.parseVenvDirective(this.glueSource)
    },
    onVenvChange(name) {
      const lines = String(this.glueSource || '').split(/\r?\n/)
      if (lines.length && /^\s*#\s*venv\s*[:=]\s*[A-Za-z0-9][A-Za-z0-9._-]*\s*$/i.test(lines[0].replace(/^\uFEFF/, ''))) {
        lines.shift()
      }
      if (name) {
        lines.unshift('# venv: ' + name)
      }
      this.glueSource = lines.join('\n')
    },
    formatSize(bytes) {
      if (!bytes) return '0 B'
      if (bytes < 1024) return bytes + ' B'
      if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB'
      return (bytes / (1024 * 1024)).toFixed(1) + ' MB'
    },
    openVenvManager() {
      this.venvDialogVisible = true
      this.loadVenvs()
    },
    deleteVenv(row) {
      this.$confirm('确认删除未使用的虚拟环境 ' + row.name + '？', '提示', { type: 'warning' }).then(() => {
        venvApi.removeVenv(row.name).then(() => {
          this.$message.success('已删除 ' + row.name)
          return this.loadVenvs()
        }).then(() => this.syncVenvSelection()).catch(() => {})
      }).catch(() => {})
    },
    handleCreate() {
      this.resetTemp()
      this.dialogStatus = 'create'
      this.dialogFormVisible = true
      this.loadVenvs().then(() => this.syncVenvSelection())
      this.$nextTick(() => {
        this.$refs['dataForm'].clearValidate()
      })
    },
    /**
     * 行操作「添加」：打开新增弹窗，并把当前行自动带入为「父任务」。
     * @param {object} row 当前行
     */
    handlerAdd(row) {
      if (this.isReadonlyRow(row)) {
        return
      }
      this.handleCreate()
      this.temp.parentJobIds = [row.id]
    },
    /**
     * 从全量任务列表中按 ID 取任务原始对象。
     * @param {Array} list 任务列表
     * @param {string|number} id 任务 ID
     * @returns {object|null}
     */
    findJobInList(list, id) {
      const target = Number(id)
      const found = (Array.isArray(list) ? list : []).find(item => item && Number(item.id) === target)
      return found || null
    },
    /**
     * 批量同步父任务的 childJobId：add 追加子任务 ID，remove 移除子任务 ID。
     * 同步前先向服务端拉取最新全量任务，避免把缓存的旧 triggerStatus 等字段经
     * 后端 BeanUtils.copyProperties 写回（否则会静默改掉父任务启停状态）。
     * 逐个顺序提交，单个失败不阻断其它父任务，最后返回失败的父任务 ID 列表。
     * @param {Array<number>} parentIds 父任务 ID 列表
     * @param {string|number} childId 子任务 ID（当前任务 ID，创建时为服务端返回的新 ID）
     * @param {'add'|'remove'} mode 同步方向
     * @returns {Promise<Array<number>>} 更新失败的父任务 ID 列表
     */
    syncParentsChildIds(parentIds, childId, mode) {
      const ids = Array.isArray(parentIds) ? parentIds : []
      if (ids.length === 0) {
        return Promise.resolve([])
      }
      return job.getJobIdList().catch(() => null).then(res => {
        const fresh = res && Array.isArray(res.content) ? res.content : null
        // 拉取失败才降级使用缓存快照
        const list = fresh || this.allJobIdList || this.jobIdList || []
        if (fresh) {
          this.allJobIdList = fresh
        }
        const failed = []
        return ids.reduce((chain, parentId) => chain.then(() => {
          const parent = this.findJobInList(list, parentId)
          if (!parent) {
            failed.push(parentId)
            return null
          }
          const before = parseChildIds(parent.childJobId).join(',')
          const nextChildJobId = mode === 'add'
            ? appendChildId(parent.childJobId, childId)
            : removeChildId(parent.childJobId, childId)
          if (nextChildJobId === before) {
            return null
          }
          const payload = sanitizeJobPayload(parent)
          payload.childJobId = nextChildJobId
          return job.updateJob(payload).catch(() => {
            failed.push(parentId)
          })
        }), Promise.resolve()).then(() => failed)
      })
    },
    createData() {
      if (this.submitting) {
        return
      }
      if (this.temp.glueType === 'BEAN' && !isJSON(this.jobJson)) {
        this.$notify({
          title: 'Fail',
          message: 'json格式错误',
          type: 'error',
          duration: 2000
        })
        return
      }
      this.submitting = true
      this.$refs['dataForm'].validate((valid) => {
        if (!valid) {
          this.submitting = false
          return
        }
        if (valid) {
          // parentJobIds 是前端字段：从提交副本剔除，this.temp 上保留以便失败后重试不丢父任务
          const parentIds = Array.isArray(this.temp.parentJobIds) ? this.temp.parentJobIds.slice() : []
          this.temp.jobJson = this.jobJson
          this.temp.glueSource = this.glueSource
          this.temp.executorHandler = this.temp.glueType === 'BEAN' ? 'executorJobHandler' : ''
          if (this.partitionField) this.temp.partitionInfo = this.partitionField + ',' + this.timeOffset + ',' + this.timeFormatType
          const payload = sanitizeJobPayload(this.temp)
          delete payload.parentJobIds
          job.createJob(payload).then(response => {
            const newJobId = response && response.content
            if (parentIds.length === 0) {
              return []
            }
            if (!newJobId) {
              // 未拿到新任务 ID 时无法挂载父任务，明确提示而不是静默成功
              this.$notify({
                title: 'Warning',
                message: '任务已创建，但未获取到新任务ID，父任务关联未更新',
                type: 'error',
                duration: 4000
              })
              return null
            }
            return this.syncParentsChildIds(parentIds, newJobId, 'add')
          }).then(failed => {
            this.fetchData()
            this.dialogFormVisible = false
            if (failed === null) {
              return
            }
            if (failed.length > 0) {
              this.$notify({
                title: 'Warning',
                message: '任务已创建，但以下父任务关联更新失败：#' + failed.join('、#'),
                type: 'error',
                duration: 5000
              })
              return
            }
            this.$notify({
              title: 'Success',
              message: 'Created Successfully',
              type: 'success',
              duration: 2000
            })
          }).catch(() => {
            // 创建失败：保留弹窗与 parentJobIds，错误提示由响应拦截器统一给出，可直接重试
          }).then(() => {
            this.submitting = false
          })
        }
      })
    },
    handlerUpdate(row) {
      if (this.isReadonlyRow(row)) {
        return
      }
      this.resetTemp()
      // 白名单拷贝：剔除 children 及所有 _ 前缀展示字段，避免污染提交给后端的载荷
      this.temp = sanitizeJobPayload(row)
      if (this.temp.jobJson) this.jobJson = JSON.parse(this.temp.jobJson)
      this.glueSource = this.temp.glueSource
      this.loadVenvs().then(() => this.syncVenvSelection())
      const sourceList = this.allJobIdList.length > 0 ? this.allJobIdList : this.jobIdList
      // 由全量任务的 childJobId 反推当前任务的父任务集合，childJobId 保持原字符串透传
      this.temp.parentJobIds = resolveParentIds(sourceList, this.temp.id)
      this.originalParentIds = this.temp.parentJobIds.slice()
      // 自身后代不可选为父任务，避免互为父子
      this.blockedParentIds = collectDescendantIds(sourceList, this.temp.id)
      if (this.temp.partitionInfo) {
        const partition = this.temp.partitionInfo.split(',')
        this.partitionField = partition[0]
        this.timeOffset = partition[1]
        this.timeFormatType = partition[2]
      }
      this.dialogStatus = 'update'
      this.dialogFormVisible = true
      this.$nextTick(() => {
        this.$refs['dataForm'].clearValidate()
      })
    },
    updateData() {
      if (this.submitting) {
        return
      }
      this.temp.jobJson = typeof (this.jobJson) !== 'string' ? JSON.stringify(this.jobJson) : this.jobJson
      if (this.temp.glueType === 'BEAN' && !isJSON(this.temp.jobJson)) {
        this.$notify({
          title: 'Fail',
          message: 'json格式错误',
          type: 'error',
          duration: 2000
        })
        return
      }
      this.submitting = true
      this.$refs['dataForm'].validate((valid) => {
        if (!valid) {
          this.submitting = false
          return
        }
        if (valid) {
          const selfId = Number(this.temp.id)
          const blocked = new Set((this.blockedParentIds || []).map(id => Number(id)))
          const nextParentIds = (Array.isArray(this.temp.parentJobIds) ? this.temp.parentJobIds : [])
            .slice()
            .filter(id => Number(id) !== selfId && !blocked.has(Number(id)))
          const originalParentIds = Array.isArray(this.originalParentIds) ? this.originalParentIds : []
          this.temp.executorHandler = this.temp.glueType === 'BEAN' ? 'executorJobHandler' : ''
          this.temp.glueSource = this.glueSource
          if (this.partitionField) this.temp.partitionInfo = this.partitionField + ',' + this.timeOffset + ',' + this.timeFormatType
          // parentJobIds 是前端字段：仅从提交副本剔除，this.temp 保留以支持失败重试/防重入
          const payload = sanitizeJobPayload(this.temp)
          delete payload.parentJobIds
          job.updateJob(payload).then(() => {
            const { added, removed } = diffParentIds(originalParentIds, nextParentIds)
            // 双向同步：新增父任务追加当前任务 ID，移除的父任务删除当前任务 ID
            return this.syncParentsChildIds(added, this.temp.id, 'add')
              .then(failedAdd => this.syncParentsChildIds(removed, this.temp.id, 'remove')
                .then(failedRemove => failedAdd.concat(failedRemove)))
          }).then(failed => {
            this.originalParentIds = nextParentIds
            this.fetchData()
            this.dialogFormVisible = false
            if (failed && failed.length > 0) {
              this.$notify({
                title: 'Warning',
                message: '任务已更新，但以下父任务关联更新失败：#' + failed.join('、#'),
                type: 'error',
                duration: 5000
              })
              return
            }
            this.$notify({
              title: 'Success',
              message: 'Update Successfully',
              type: 'success',
              duration: 2000
            })
          }).catch(() => {
            // 更新失败：保留弹窗与 parentJobIds，错误提示由响应拦截器统一给出，可直接重试
          }).then(() => {
            this.submitting = false
          })
        }
      })
    },
    handlerDelete(row) {
      if (this.isReadonlyRow(row)) {
        return
      }
      this.$confirm('确定删除吗？', '提示', {
        confirmButtonText: '确定',
        cancelButtonText: '取消',
        type: 'warning'
      }).then(() => {
        job.removeJob(row.id).then(response => {
          this.fetchData()
          this.$notify({
            title: 'Success',
            message: 'Delete Successfully',
            type: 'success',
            duration: 2000
          })
        })
      })
    },
    handlerExecute(row) {
      if (this.isReadonlyRow(row)) {
        return
      }
      this.$confirm('确定执行吗？', '提示', {
        confirmButtonText: '确定',
        cancelButtonText: '取消',
        type: 'warning'
      }).then(() => {
        const param = {}
        param.jobId = row.id
        param.executorParam = row.executorParam
        job.triggerJob(param).then(response => {
          this.$notify({
            title: 'Success',
            message: 'Execute Successfully',
            type: 'success',
            duration: 2000
          })
        })
      })
    },
    // 查看日志
    handlerViewLog(row) {
      if (this.isReadonlyRow(row)) {
        return
      }
      this.$router.push({ path: '/datax/log/jobLog', query: { jobId: row.id }})
    },
    handlerStart(row) {
      job.startJob(row.id).then(response => {
        this.$notify({
          title: 'Success',
          message: 'Start Successfully',
          type: 'success',
          duration: 2000
        })
      })
    },
    handlerStop(row) {
      job.stopJob(row.id).then(response => {
        this.$notify({
          title: 'Success',
          message: 'Start Successfully',
          type: 'success',
          duration: 2000
        })
      })
    },
    changeSwitch(row) {
      if (this.isReadonlyRow(row)) {
        return
      }
      row.triggerStatus === 1 ? this.handlerStart(row) : this.handlerStop(row)
    },
    nextTriggerTime(row) {
      if (this.isReadonlyRow(row)) {
        return
      }
      job.nextTriggerTime(row.jobCron).then(response => {
        const { content } = response
        this.triggerNextTimes = content.join('<br>')
      })
    },
    loadById(row) {
      if (this.isReadonlyRow(row)) {
        return
      }
      executor.loadById(row.jobGroup).then(response => {
        this.registerNode = []
        const { content } = response
        this.registerNode.push(content)
      })
    }
  }
}
</script>

<style>
  /* 任务树形表格：对齐若依（RuoYi）系统菜单表格视觉，仅作用于本页表格 */
  .job-tree-table .el-table__header-wrapper th.el-table__cell {
    background-color: #f8f8f9;
    color: #333333;
    font-size: 13px;
    font-weight: 700;
    padding: 8px 0;
    border-bottom: 1px solid #ebeef5;
  }
  .job-tree-table td.el-table__cell {
    padding: 7px 0;
    font-size: 13px;
    color: #333333;
    background-color: #ffffff;
    border-bottom: 1px solid #ebeef5;
  }
  .job-tree-table th.el-table__cell .cell {
    line-height: 20px;
  }
  .job-tree-table td.el-table__cell .cell {
    line-height: 20px;
  }
  /* Cron：单行显示，超长省略号隐藏，悬停 title 看完整表达式 */
  .job-tree-table .job-tree-cron .cell {
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    line-height: 20px;
    font-size: 13px;
  }
  .job-tree-table .job-tree-cron .cell > span {
    display: inline-block;
    max-width: 100%;
    overflow: hidden;
    text-overflow: ellipsis;
    vertical-align: middle;
  }
  .job-tree-table.el-table--border th.el-table__cell,
  .job-tree-table.el-table--border td.el-table__cell {
    border-right: 1px solid #ebeef5;
  }
  .job-tree-table.el-table--enable-row-hover .el-table__body tr:hover > td.el-table__cell {
    background-color: #f5f7fa;
  }
  /* 树展开箭头统一由任务名称列绘制，隐藏首列（ID）原生前缀 */
  .job-tree-table .el-table__expand-icon,
  .job-tree-table .el-table__indent,
  .job-tree-table .el-table__placeholder {
    display: none;
  }
  .job-tree-table .job-tree-toggle {
    display: inline-block;
    width: 18px;
    margin-right: 4px;
    color: #909399;
    font-size: 12px;
    line-height: 20px;
    text-align: center;
    vertical-align: middle;
    cursor: pointer;
    transition: transform 0.2s ease;
  }
  .job-tree-table .job-tree-toggle.is-expanded {
    transform: rotate(90deg);
  }
  .job-tree-table .job-tree-toggle-placeholder {
    display: inline-block;
    width: 22px;
  }
  /* 路由策略、执行状态：单元格内容单行显示 */
  .job-tree-table .job-tree-nowrap .cell {
    white-space: nowrap;
    word-break: keep-all;
  }
  /* 操作列：5 个文字按钮单行紧凑排列（12px 字号 + 4px 间距），不换行不挤压 */
  .job-tree-table .job-tree-actions .cell {
    white-space: nowrap;
    padding: 0 3px;
  }
  .job-tree-table .job-tree-actions .el-button--text {
    font-size: 12px;
    line-height: 20px;
    padding: 0;
    border: 0;
    margin-left: 0;
    margin-right: 4px;
  }
  .job-tree-table .job-tree-actions .el-button--text:last-child {
    margin-right: 0;
  }
  .job-tree-table .job-tree-actions .job-action-danger {
    color: #F56C6C;
  }
  .job-tree-table .job-tree-actions .job-action-danger:hover,
  .job-tree-table .job-tree-actions .job-action-danger:focus {
    color: #f78989;
  }
  .venv-toolbar {
    margin-bottom: 8px;
  }
  .venv-hint {
    margin-top: 4px;
    font-size: 12px;
    color: #909399;
    line-height: 18px;
  }
  .venv-hint code {
    background: #f5f7fa;
    padding: 1px 4px;
    border-radius: 2px;
  }
</style>
