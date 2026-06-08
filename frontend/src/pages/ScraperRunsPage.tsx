import { App, Button, Space, Table, Tag, Tooltip, Typography } from "antd";
import { PlayCircleOutlined, ReloadOutlined } from "@ant-design/icons";
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { scraperApi } from "../api/endpoints";
import type { ScrapeJob } from "../api/types";
import type { ColumnsType } from "antd/es/table";
import dayjs from "dayjs";

const { Title } = Typography;

const STATUS_COLORS: Record<string, string> = {
  pending: "default",
  running: "processing",
  success: "success",
  partial: "warning",
  failed: "error",
  cancelled: "default",
};

export default function ScraperRunsPage() {
  const { message } = App.useApp();
  const qc = useQueryClient();
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);

  const { data, isLoading, refetch } = useQuery({
    queryKey: ["scrape-jobs", page, pageSize],
    queryFn: () => scraperApi.listJobs(page, pageSize),
    refetchInterval: 10_000,
  });

  const handleTrigger = async () => {
    try {
      const job = await scraperApi.trigger();
      message.success(`Scrape #${job.job_id} queued.`);
      qc.invalidateQueries({ queryKey: ["scrape-jobs"] });
    } catch (e: any) {
      message.error(e.message);
    }
  };

  const columns: ColumnsType<ScrapeJob> = [
    { title: "ID", dataIndex: "id", key: "id", width: 80 },
    {
      title: "Status",
      dataIndex: "status",
      key: "status",
      render: (s: string) => <Tag color={STATUS_COLORS[s] || "default"}>{s.toUpperCase()}</Tag>,
    },
    { title: "Trigger", dataIndex: "trigger", key: "trigger", width: 110 },
    { title: "By", dataIndex: "triggered_by", key: "triggered_by", width: 140 },
    {
      title: "Started",
      dataIndex: "started_at",
      key: "started_at",
      render: (v) => (v ? dayjs(v).format("YYYY-MM-DD HH:mm") : "—"),
    },
    {
      title: "Completed",
      dataIndex: "completed_at",
      key: "completed_at",
      render: (v) => (v ? dayjs(v).format("YYYY-MM-DD HH:mm") : "—"),
    },
    {
      title: "Products",
      dataIndex: "total_products",
      key: "total_products",
      align: "right",
    },
    {
      title: "Prices",
      dataIndex: "total_prices",
      key: "total_prices",
      align: "right",
    },
    {
      title: "Errors",
      dataIndex: "error_count",
      key: "error_count",
      align: "right",
      render: (v: number, row) =>
        v > 0 ? (
          <Tooltip title={row.error_log || ""}>
            <Tag color="red">{v}</Tag>
          </Tooltip>
        ) : (
          0
        ),
    },
  ];

  return (
    <div className="page-container">
      <div style={{ display: "flex", justifyContent: "space-between" }}>
        <Title level={3}>Scrape Runs</Title>
        <Space>
          <Button icon={<ReloadOutlined />} onClick={() => refetch()}>
            Refresh
          </Button>
          <Button type="primary" icon={<PlayCircleOutlined />} onClick={handleTrigger}>
            Trigger now
          </Button>
        </Space>
      </div>
      <Table
        rowKey="id"
        loading={isLoading}
        columns={columns}
        dataSource={data?.items || []}
        pagination={{
          current: page,
          pageSize,
          total: data?.total || 0,
          showSizeChanger: true,
          onChange: (p, s) => {
            setPage(p);
            setPageSize(s);
          },
        }}
      />
    </div>
  );
}
