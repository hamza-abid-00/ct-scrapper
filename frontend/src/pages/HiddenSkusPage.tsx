import { App, Button, Popconfirm, Space, Table, Tag, Typography } from "antd";
import { ReloadOutlined, UndoOutlined } from "@ant-design/icons";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { productsApi } from "../api/endpoints";
import type { Product, ProductFilters, ProductType } from "../api/types";
import type { ColumnsType } from "antd/es/table";
import ProductFiltersBar from "../components/ProductFiltersBar";
import { useDebounce } from "../hooks/useDebounce";

const { Title } = Typography;

const TYPE_TAG: Record<ProductType, { color: string; label: string }> = {
  clearance: { color: "red", label: "Clearance" },
  sale: { color: "orange", label: "Sale" },
  regular: { color: "default", label: "Regular" },
};

const formatSku = (sku: string): string => {
  if (!sku || sku.includes("-")) return sku;
  const clean = sku.replace(/[^A-Za-z0-9]/g, "").toUpperCase();
  if (clean.length === 8) {
    return `${clean.slice(0, 3)}-${clean.slice(3, 7)}-${clean.slice(7)}`;
  }
  return sku;
};

export default function HiddenSkusPage() {
  const { message } = App.useApp();
  const [filters, setFilters] = useState<ProductFilters>({});
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(50);
  const [selectedKeys, setSelectedKeys] = useState<React.Key[]>([]);
  const debouncedFilters = useDebounce(filters, 350);

  const { data, isLoading, refetch } = useQuery({
    queryKey: ["hidden-products", debouncedFilters, page, pageSize],
    queryFn: () =>
      productsApi.list({
        ...debouncedFilters,
        hidden_only: true,
        page,
        page_size: pageSize,
      }),
  });

  const handleRestore = async (id: number) => {
    await productsApi.unhide(id);
    message.success("Product restored.");
    refetch();
  };

  const handleBulkRestore = async () => {
    if (selectedKeys.length === 0) return;
    await Promise.all(selectedKeys.map((k) => productsApi.unhide(Number(k))));
    message.success(`Restored ${selectedKeys.length} product(s).`);
    setSelectedKeys([]);
    refetch();
  };

  const columns: ColumnsType<Product> = [
    { title: "Name", dataIndex: "name", key: "name", width: 320 },
    {
      title: "SKU",
      dataIndex: "sku",
      key: "sku",
      width: 140,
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
    { title: "Brand", dataIndex: "brand", key: "brand", width: 150 },
    { title: "Category", dataIndex: "category", key: "category", width: 150 },
    {
      title: "Price Range",
      key: "price_range",
      width: 160,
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
      title: "Actions",
      key: "actions",
      width: 140,
      render: (_, row) => (
        <Popconfirm title="Restore this product?" onConfirm={() => handleRestore(row.id)}>
          <Button size="small" icon={<UndoOutlined />}>
            Restore
          </Button>
        </Popconfirm>
      ),
    },
  ];

  return (
    <div className="page-container">
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
        <Title level={3} style={{ margin: 0 }}>
          Hidden SKUs
        </Title>
        <Button icon={<ReloadOutlined />} onClick={() => refetch()}>
          Refresh
        </Button>
      </div>
      <p style={{ color: "#888", marginTop: 4 }}>
        {data?.total?.toLocaleString() || 0} excluded products. Filter by price, brand, category or
        type — then restore any of them to bring them back into the main view.
      </p>

      <ProductFiltersBar value={filters} onChange={(f) => { setFilters(f); setPage(1); }} />

      <div style={{ marginBottom: 8 }}>
        <Space>
          <span>{selectedKeys.length} selected</span>
          <Popconfirm
            title="Restore all selected products?"
            disabled={selectedKeys.length === 0}
            onConfirm={handleBulkRestore}
          >
            <Button
              size="small"
              icon={<UndoOutlined />}
              disabled={selectedKeys.length === 0}
            >
              Bulk restore
            </Button>
          </Popconfirm>
        </Space>
      </div>

      <Table
        rowKey="id"
        loading={isLoading}
        columns={columns}
        dataSource={data?.items || []}
        rowSelection={{
          selectedRowKeys: selectedKeys,
          onChange: setSelectedKeys,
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
          showTotal: (t) => `${t.toLocaleString()} hidden products`,
        }}
        scroll={{ x: "max-content" }}
      />
    </div>
  );
}
