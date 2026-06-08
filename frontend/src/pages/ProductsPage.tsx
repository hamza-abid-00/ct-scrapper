import { useState } from "react";
import {
  App,
  Button,
  Input,
  Popconfirm,
  Space,
  Table,
  Tag,
  Typography,
} from "antd";
import {
  EditOutlined,
  EyeInvisibleOutlined,
  ReloadOutlined,
} from "@ant-design/icons";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnsType, TableProps } from "antd/es/table";

import { productsApi, scraperApi } from "../api/endpoints";
import type {
  AsinMarketplace,
  Product,
  ProductFilters,
  ProductType,
} from "../api/types";
import ProductFiltersBar from "../components/ProductFiltersBar";
import StorePricesPanel from "../components/StorePricesPanel";
import { useDebounce } from "../hooks/useDebounce";

const { Title } = Typography;

const TYPE_TAG: Record<ProductType, { color: string; label: string }> = {
  clearance: { color: "red", label: "Clearance" },
  sale: { color: "orange", label: "Sale" },
  regular: { color: "default", label: "Regular" },
};

const formatSku = (sku: string): string => {
  if (!sku) return sku;
  if (sku.includes("-")) return sku;
  const clean = sku.replace(/[^A-Za-z0-9]/g, "").toUpperCase();
  if (clean.length === 8) {
    return `${clean.slice(0, 3)}-${clean.slice(3, 7)}-${clean.slice(7)}`;
  }
  return sku;
};

const amazonUrl = (marketplace: AsinMarketplace, asin: string) =>
  `https://www.amazon.${marketplace}/dp/${encodeURIComponent(asin)}`;

interface AsinCellProps {
  productId: number;
  marketplace: AsinMarketplace;
  value: string | null | undefined;
  onSaved: () => void;
}

function AsinCell({ productId, marketplace, value, onSaved }: AsinCellProps) {
  const { message } = App.useApp();
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(value || "");

  const save = async (next: string) => {
    const cleaned = next.trim().toUpperCase();
    if (cleaned === (value || "")) {
      setEditing(false);
      return;
    }
    try {
      await productsApi.updateAsin(productId, marketplace, cleaned || null);
      message.success(`ASIN (.${marketplace}) saved.`);
      setEditing(false);
      onSaved();
    } catch (e: any) {
      message.error(e?.message || "Failed to save ASIN.");
    }
  };

  if (editing || !value) {
    return (
      <Input
        autoFocus={editing}
        size="small"
        defaultValue={value || ""}
        placeholder={`Enter .${marketplace} ASIN`}
        onPressEnter={(e) => save((e.target as HTMLInputElement).value)}
        onBlur={(e) => save(e.target.value)}
        onChange={(e) => setDraft(e.target.value)}
        value={editing ? draft : undefined}
      />
    );
  }

  return (
    <Space size={4} wrap={false}>
      <a
        href={amazonUrl(marketplace, value)}
        target="_blank"
        rel="noreferrer"
        style={{ fontFamily: "monospace" }}
      >
        {value}
      </a>
      <Button
        size="small"
        type="text"
        icon={<EditOutlined />}
        onClick={() => {
          setDraft(value);
          setEditing(true);
        }}
      />
    </Space>
  );
}

export default function ProductsPage() {
  const { message } = App.useApp();
  const qc = useQueryClient();
  const [filters, setFilters] = useState<ProductFilters>({});
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(50);
  const [sort, setSort] = useState<{ by: string; dir: "asc" | "desc" }>({
    by: "name",
    dir: "asc",
  });
  const [selectedKeys, setSelectedKeys] = useState<React.Key[]>([]);
  const debouncedFilters = useDebounce(filters, 350);

  const { data, isLoading, refetch } = useQuery({
    queryKey: ["products", debouncedFilters, page, pageSize, sort],
    queryFn: () =>
      productsApi.list({
        ...debouncedFilters,
        page,
        page_size: pageSize,
        sort_by: sort.by,
        sort_dir: sort.dir,
      }),
  });

  // Map antd column keys → backend sort fields.
  const SORT_FIELD: Record<string, string> = {
    name: "name",
    price_range: "min_price",
    store_count: "store_count",
  };

  const handleTableChange: TableProps<Product>["onChange"] = (_p, _f, sorter) => {
    const s = Array.isArray(sorter) ? sorter[0] : sorter;
    if (s && s.order) {
      setSort({
        by: SORT_FIELD[String(s.columnKey)] || "name",
        dir: s.order === "descend" ? "desc" : "asc",
      });
    } else {
      setSort({ by: "name", dir: "asc" });
    }
    setPage(1);
  };

  const sortOrderFor = (key: string) =>
    SORT_FIELD[key] === sort.by
      ? sort.dir === "desc"
        ? ("descend" as const)
        : ("ascend" as const)
      : null;

  const handleTriggerScrape = async () => {
    try {
      const job = await scraperApi.trigger();
      message.success(`Scrape job #${job.job_id} triggered.`);
      qc.invalidateQueries({ queryKey: ["scrape-jobs"] });
    } catch (e: any) {
      message.error(e.message);
    }
  };

  const handleHide = async (id: number) => {
    await productsApi.hide(id);
    message.success("Product hidden.");
    refetch();
  };

  const handleBulkHide = async () => {
    if (selectedKeys.length === 0) return;
    await productsApi.bulkHide(selectedKeys.map(Number));
    message.success(`Hid ${selectedKeys.length} products.`);
    setSelectedKeys([]);
    refetch();
  };

  const columns: ColumnsType<Product> = [
    {
      title: "Name",
      dataIndex: "name",
      key: "name",
      width: 320,
      sorter: true,
      sortOrder: sortOrderFor("name"),
      render: (n: string, row) => (
        <div>
          <div style={{ fontWeight: 600 }}>{n}</div>
          {row.product_url && (
            <a href={row.product_url} target="_blank" rel="noreferrer" style={{ fontSize: 12 }}>
              View on Canadian Tire ↗
            </a>
          )}
        </div>
      ),
    },
    {
      title: "SKU",
      dataIndex: "sku",
      key: "sku",
      width: 130,
      render: (s: string) => (
        <span style={{ fontFamily: "monospace" }}>{formatSku(s)}</span>
      ),
    },
    {
      title: "Type",
      dataIndex: "product_type",
      key: "product_type",
      width: 110,
      render: (t: ProductType) => {
        const meta = TYPE_TAG[t] || TYPE_TAG.regular;
        return <Tag color={meta.color}>{meta.label}</Tag>;
      },
    },
    {
      title: "ASIN (.com)",
      dataIndex: "asin_com",
      key: "asin_com",
      width: 180,
      render: (asin: string | null, row) => (
        <AsinCell
          productId={row.id}
          marketplace="com"
          value={asin}
          onSaved={refetch}
        />
      ),
    },
    {
      title: "ASIN (.ca)",
      dataIndex: "asin_ca",
      key: "asin_ca",
      width: 180,
      render: (asin: string | null, row) => (
        <AsinCell
          productId={row.id}
          marketplace="ca"
          value={asin}
          onSaved={refetch}
        />
      ),
    },
    { title: "Brand", dataIndex: "brand", key: "brand", width: 130 },
    { title: "Category", dataIndex: "category", key: "category", width: 150 },
    {
      title: "Price Range",
      key: "price_range",
      width: 160,
      sorter: true,
      sortOrder: sortOrderFor("price_range"),
      render: (_, row) =>
        row.min_price && row.max_price ? (
          <span>
            <span className="price-badge">${row.min_price}</span>
            {row.min_price !== row.max_price && (
              <>
                {" – "}
                <span className="price-badge">${row.max_price}</span>
              </>
            )}
          </span>
        ) : (
          <Tag>—</Tag>
        ),
    },
    {
      title: "Stores",
      dataIndex: "store_count",
      key: "store_count",
      width: 90,
      align: "right",
      sorter: true,
      sortOrder: sortOrderFor("store_count"),
    },
    {
      title: "Actions",
      key: "actions",
      width: 120,
      render: (_, row) => (
        <Popconfirm title={`Hide "${row.name}"?`} onConfirm={() => handleHide(row.id)}>
          <Button size="small" icon={<EyeInvisibleOutlined />} danger>
            Hide
          </Button>
        </Popconfirm>
      ),
    },
  ];

  return (
    <div className="page-container">
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
        <Title level={3} style={{ margin: 0 }}>
          Products
        </Title>
        <Space>
          <Button icon={<ReloadOutlined />} onClick={() => refetch()}>
            Refresh
          </Button>
          <Button type="primary" onClick={handleTriggerScrape}>
            Trigger scrape now
          </Button>
        </Space>
      </div>
      <p style={{ color: "#888", marginTop: 4 }}>
        {data?.total?.toLocaleString() || 0} unique products. Expand a row to see per-store
        pricing.
      </p>

      <ProductFiltersBar value={filters} onChange={(f) => { setFilters(f); setPage(1); }} />

      <div style={{ marginBottom: 8 }}>
        <Space>
          <span>{selectedKeys.length} selected</span>
          <Popconfirm
            title="Hide all selected products?"
            disabled={selectedKeys.length === 0}
            onConfirm={handleBulkHide}
          >
            <Button
              size="small"
              danger
              icon={<EyeInvisibleOutlined />}
              disabled={selectedKeys.length === 0}
            >
              Bulk hide
            </Button>
          </Popconfirm>
        </Space>
      </div>

      <Table
        rowKey="id"
        size="middle"
        loading={isLoading}
        columns={columns}
        dataSource={data?.items || []}
        onChange={handleTableChange}
        rowSelection={{
          selectedRowKeys: selectedKeys,
          onChange: setSelectedKeys,
        }}
        expandable={{
          expandedRowRender: (row) => <StorePricesPanel productId={row.id} />,
        }}
        pagination={{
          current: page,
          pageSize,
          total: data?.total || 0,
          showSizeChanger: true,
          pageSizeOptions: ["20", "50", "100", "200"],
          onChange: (p, s) => {
            setPage(p);
            setPageSize(s);
          },
          showTotal: (t) => `${t.toLocaleString()} products`,
        }}
        scroll={{ x: "max-content" }}
      />
    </div>
  );
}
