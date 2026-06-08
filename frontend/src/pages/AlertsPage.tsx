import {
  App,
  Button,
  Drawer,
  Form,
  Input,
  InputNumber,
  Modal,
  Popconfirm,
  Select,
  Space,
  Switch,
  Table,
  Tag,
  Typography,
} from "antd";
import {
  BellOutlined,
  DeleteOutlined,
  EditOutlined,
  HistoryOutlined,
  PlusOutlined,
  ThunderboltOutlined,
} from "@ant-design/icons";
import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { alertsApi, productsApi } from "../api/endpoints";
import type { PriceAlert } from "../api/types";
import type { ColumnsType } from "antd/es/table";
import dayjs from "dayjs";

const { Title } = Typography;

export default function AlertsPage() {
  const { message } = App.useApp();
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState<PriceAlert | null>(null);
  const [search, setSearch] = useState("");
  const [logsDrawer, setLogsDrawer] = useState<PriceAlert | null>(null);
  const [form] = Form.useForm();

  const { data: alerts = [], isLoading } = useQuery({
    queryKey: ["alerts"],
    queryFn: alertsApi.list,
  });

  const { data: productsPage } = useQuery({
    queryKey: ["alert-product-search", search],
    queryFn: () => productsApi.list({ search, page: 1, page_size: 25 }),
    enabled: open,
  });

  const productLookup = useMemo(() => {
    const m = new Map<number, string>();
    productsPage?.items.forEach((p) => m.set(p.id, `${p.name} (${p.sku})`));
    alerts.forEach((a) => {
      if (!m.has(a.product_id)) m.set(a.product_id, `Product #${a.product_id}`);
    });
    return m;
  }, [productsPage, alerts]);

  const upsert = useMutation({
    mutationFn: async (v: any) => {
      const payload = {
        product_id: v.product_id,
        email: v.email,
        min_price: Number(v.min_price),
        max_price: Number(v.max_price),
        is_active: v.is_active,
        label: v.label,
      };
      if (editing) return alertsApi.update(editing.id, payload);
      return alertsApi.create(payload);
    },
    onSuccess: () => {
      message.success("Alert saved.");
      qc.invalidateQueries({ queryKey: ["alerts"] });
      setOpen(false);
      setEditing(null);
      form.resetFields();
    },
    onError: (e: any) => message.error(e.message),
  });

  const remove = useMutation({
    mutationFn: (id: number) => alertsApi.remove(id),
    onSuccess: () => {
      message.success("Deleted.");
      qc.invalidateQueries({ queryKey: ["alerts"] });
    },
  });

  const evaluate = useMutation({
    mutationFn: () => alertsApi.evaluate(),
    onSuccess: (res) => {
      message.success(res.message || "Alerts evaluated.");
      qc.invalidateQueries({ queryKey: ["alerts"] });
      qc.invalidateQueries({ queryKey: ["alert-logs"] });
    },
    onError: (e: any) =>
      message.error(e?.response?.data?.detail || e.message || "Evaluation failed."),
  });

  const openEdit = (row: PriceAlert | null) => {
    setEditing(row);
    setOpen(true);
    if (row) form.setFieldsValue(row);
    else form.resetFields();
  };

  const columns: ColumnsType<PriceAlert> = [
    {
      title: "Product",
      dataIndex: "product_id",
      key: "product",
      render: (id: number) => productLookup.get(id) || `Product #${id}`,
    },
    { title: "Email", dataIndex: "email", key: "email" },
    {
      title: "Range",
      key: "range",
      render: (_, row) => (
        <span>
          ${row.min_price} – ${row.max_price}
        </span>
      ),
    },
    {
      title: "Status",
      dataIndex: "is_active",
      key: "is_active",
      render: (v: boolean) =>
        v ? <Tag color="green">Active</Tag> : <Tag>Paused</Tag>,
    },
    {
      title: "Last triggered",
      dataIndex: "last_triggered_at",
      key: "last_triggered_at",
      render: (v) => (v ? dayjs(v).format("YYYY-MM-DD HH:mm") : "—"),
    },
    {
      title: "Actions",
      key: "actions",
      render: (_, row) => (
        <Space>
          <Button size="small" icon={<HistoryOutlined />} onClick={() => setLogsDrawer(row)}>
            Logs
          </Button>
          <Button size="small" icon={<EditOutlined />} onClick={() => openEdit(row)} />
          <Popconfirm title="Delete this alert?" onConfirm={() => remove.mutate(row.id)}>
            <Button size="small" danger icon={<DeleteOutlined />} />
          </Popconfirm>
        </Space>
      ),
    },
  ];

  return (
    <div className="page-container">
      <div style={{ display: "flex", justifyContent: "space-between" }}>
        <Title level={3}>
          <BellOutlined /> Price Alerts
        </Title>
        <Space>
          <Button
            icon={<ThunderboltOutlined />}
            loading={evaluate.isPending}
            onClick={() => evaluate.mutate()}
          >
            Evaluate now
          </Button>
          <Button type="primary" icon={<PlusOutlined />} onClick={() => openEdit(null)}>
            New alert
          </Button>
        </Space>
      </div>
      <p style={{ color: "#888" }}>
        Get an email when a tracked product's price (in any store) falls within your target range.
      </p>

      <Table
        rowKey="id"
        loading={isLoading}
        columns={columns}
        dataSource={alerts}
        pagination={false}
      />

      <Modal
        title={editing ? "Edit alert" : "New price alert"}
        open={open}
        onCancel={() => setOpen(false)}
        onOk={() => form.validateFields().then((v) => upsert.mutate(v))}
        confirmLoading={upsert.isPending}
      >
        <Form form={form} layout="vertical">
          <Form.Item
            label="Product"
            name="product_id"
            rules={[{ required: true, message: "Pick a product." }]}
          >
            <Select
              showSearch
              placeholder="Search products by name or SKU"
              filterOption={false}
              onSearch={setSearch}
              options={(productsPage?.items || []).map((p) => ({
                value: p.id,
                label: `${p.name} — ${p.sku}`,
              }))}
            />
          </Form.Item>
          <Form.Item label="Email" name="email" rules={[{ required: true, type: "email" }]}>
            <Input placeholder="alerts@example.com" />
          </Form.Item>
          <Space style={{ width: "100%" }} size={12}>
            <Form.Item label="Min price (>=)" name="min_price" rules={[{ required: true }]}>
              <InputNumber min={0} step={0.01} style={{ width: "100%" }} />
            </Form.Item>
            <Form.Item label="Max price (<=)" name="max_price" rules={[{ required: true }]}>
              <InputNumber min={0} step={0.01} style={{ width: "100%" }} />
            </Form.Item>
          </Space>
          <Form.Item label="Label (optional)" name="label">
            <Input placeholder="e.g. Holiday sale watch" />
          </Form.Item>
          <Form.Item label="Active" name="is_active" valuePropName="checked" initialValue={true}>
            <Switch />
          </Form.Item>
        </Form>
      </Modal>

      <Drawer
        open={!!logsDrawer}
        onClose={() => setLogsDrawer(null)}
        title={`Notification history${logsDrawer ? ` — Alert #${logsDrawer.id}` : ""}`}
        width={640}
      >
        {logsDrawer && <AlertLogs alertId={logsDrawer.id} />}
      </Drawer>
    </div>
  );
}

function AlertLogs({ alertId }: { alertId: number }) {
  const { data = [], isLoading } = useQuery({
    queryKey: ["alert-logs", alertId],
    queryFn: () => alertsApi.logs(alertId),
  });

  return (
    <Table
      rowKey="id"
      size="small"
      loading={isLoading}
      pagination={false}
      dataSource={data}
      columns={[
        {
          title: "Store",
          dataIndex: "store",
          key: "store",
          render: (s) => `${s.name}${s.city ? ` — ${s.city}` : ""}`,
        },
        {
          title: "Price",
          dataIndex: "triggered_price",
          key: "triggered_price",
          render: (v) => <span className="price-badge">${v}</span>,
        },
        {
          title: "Sent",
          dataIndex: "sent_at",
          key: "sent_at",
          render: (v) => (v ? dayjs(v).format("YYYY-MM-DD HH:mm") : "—"),
        },
        {
          title: "Status",
          dataIndex: "delivery_status",
          key: "delivery_status",
          render: (v: string) => (
            <Tag color={v === "sent" ? "green" : v === "failed" ? "red" : "default"}>{v}</Tag>
          ),
        },
      ]}
    />
  );
}
