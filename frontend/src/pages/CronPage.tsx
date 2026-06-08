import {
  App,
  Button,
  Form,
  Input,
  Modal,
  Popconfirm,
  Space,
  Switch,
  Table,
  Tag,
  Typography,
} from "antd";
import {
  DeleteOutlined,
  EditOutlined,
  PlayCircleOutlined,
  PlusOutlined,
} from "@ant-design/icons";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { cronApi } from "../api/endpoints";
import type { CronSchedule } from "../api/types";
import type { ColumnsType } from "antd/es/table";
import dayjs from "dayjs";

const { Title } = Typography;

const CRON_PRESETS = [
  { label: "Every hour", value: "0 * * * *" },
  { label: "Every 6 hours", value: "0 */6 * * *" },
  { label: "Daily at 02:00", value: "0 2 * * *" },
  { label: "Twice daily (06:00 & 18:00)", value: "0 6,18 * * *" },
  { label: "Weekly (Sunday 03:00)", value: "0 3 * * 0" },
];

export default function CronPage() {
  const { message } = App.useApp();
  const qc = useQueryClient();
  const [editing, setEditing] = useState<CronSchedule | null>(null);
  const [open, setOpen] = useState(false);
  const [form] = Form.useForm();

  const { data: schedules = [], isLoading } = useQuery({
    queryKey: ["cron"],
    queryFn: cronApi.list,
  });

  const upsert = useMutation({
    mutationFn: async (values: any) => {
      if (editing) {
        return cronApi.update(editing.id, values);
      }
      return cronApi.create(values);
    },
    onSuccess: () => {
      message.success("Schedule saved.");
      qc.invalidateQueries({ queryKey: ["cron"] });
      setOpen(false);
      setEditing(null);
      form.resetFields();
    },
    onError: (e: any) => message.error(e.message),
  });

  const toggle = useMutation({
    mutationFn: (id: number) => cronApi.toggle(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["cron"] }),
  });

  const remove = useMutation({
    mutationFn: (id: number) => cronApi.remove(id),
    onSuccess: () => {
      message.success("Deleted.");
      qc.invalidateQueries({ queryKey: ["cron"] });
    },
  });

  const runNow = useMutation({
    mutationFn: (id: number) => cronApi.runNow(id),
    onSuccess: (res) => {
      message.success(`Scrape job #${res.job_id} dispatched.`);
      qc.invalidateQueries({ queryKey: ["cron"] });
      qc.invalidateQueries({ queryKey: ["scrape-jobs"] });
    },
    onError: (e: any) =>
      message.error(e?.response?.data?.detail || e.message || "Failed to run schedule."),
  });

  const openEdit = (row: CronSchedule | null) => {
    setEditing(row);
    setOpen(true);
    if (row) form.setFieldsValue(row);
    else form.resetFields();
  };

  const columns: ColumnsType<CronSchedule> = [
    { title: "Name", dataIndex: "name", key: "name" },
    {
      title: "Cron",
      dataIndex: "cron_expression",
      key: "cron",
      render: (v) => <code>{v}</code>,
    },
    {
      title: "Status",
      key: "status",
      render: (_, row) => (
        <Space>
          <Switch
            size="small"
            checked={row.is_active}
            onChange={() => toggle.mutate(row.id)}
          />
          <Tag color={row.is_active ? "green" : "default"}>
            {row.is_active ? "Active" : "Paused"}
          </Tag>
        </Space>
      ),
    },
    {
      title: "Last run",
      dataIndex: "last_run_at",
      key: "last_run_at",
      render: (v) => (v ? dayjs(v).format("YYYY-MM-DD HH:mm") : "—"),
    },
    {
      title: "Next run",
      dataIndex: "next_run_at",
      key: "next_run_at",
      render: (v) => (v ? dayjs(v).format("YYYY-MM-DD HH:mm") : "—"),
    },
    {
      title: "Actions",
      key: "actions",
      render: (_, row) => (
        <Space>
          <Popconfirm
            title="Run this scrape now?"
            onConfirm={() => runNow.mutate(row.id)}
          >
            <Button
              size="small"
              type="primary"
              ghost
              icon={<PlayCircleOutlined />}
              loading={runNow.isPending && runNow.variables === row.id}
            >
              Run now
            </Button>
          </Popconfirm>
          <Button size="small" icon={<EditOutlined />} onClick={() => openEdit(row)} />
          <Popconfirm title="Delete this schedule?" onConfirm={() => remove.mutate(row.id)}>
            <Button size="small" danger icon={<DeleteOutlined />} />
          </Popconfirm>
        </Space>
      ),
    },
  ];

  return (
    <div className="page-container">
      <div style={{ display: "flex", justifyContent: "space-between" }}>
        <Title level={3}>Scraper Schedules</Title>
        <Button type="primary" icon={<PlusOutlined />} onClick={() => openEdit(null)}>
          New schedule
        </Button>
      </div>
      <Table
        rowKey="id"
        loading={isLoading}
        columns={columns}
        dataSource={schedules}
        pagination={false}
      />

      <Modal
        title={editing ? "Edit schedule" : "New schedule"}
        open={open}
        onCancel={() => setOpen(false)}
        onOk={() => form.validateFields().then((v) => upsert.mutate(v))}
        confirmLoading={upsert.isPending}
      >
        <Form form={form} layout="vertical">
          <Form.Item name="name" label="Name" rules={[{ required: true }]}>
            <Input placeholder="Nightly full scrape" />
          </Form.Item>
          <Form.Item
            name="cron_expression"
            label="Cron expression (5 fields: m h dom mon dow)"
            rules={[{ required: true }]}
            help="Example: '0 */6 * * *' = every 6 hours"
          >
            <Input placeholder="0 2 * * *" />
          </Form.Item>
          <Space wrap>
            {CRON_PRESETS.map((p) => (
              <Button
                key={p.value}
                size="small"
                onClick={() => form.setFieldValue("cron_expression", p.value)}
              >
                {p.label}
              </Button>
            ))}
          </Space>
          <Form.Item name="description" label="Description" style={{ marginTop: 12 }}>
            <Input.TextArea rows={2} />
          </Form.Item>
          <Form.Item name="is_active" label="Active" valuePropName="checked" initialValue={true}>
            <Switch />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}
