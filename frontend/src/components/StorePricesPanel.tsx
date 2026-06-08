import { Table, Tag } from "antd";
import { useQuery } from "@tanstack/react-query";
import { productsApi } from "../api/endpoints";

interface Props {
  productId: number;
}

export default function StorePricesPanel({ productId }: Props) {
  const { data, isLoading } = useQuery({
    queryKey: ["product-detail", productId],
    queryFn: () => productsApi.detail(productId),
  });

  const rows = (data?.prices || []).map((p) => ({
    key: p.id,
    store: `${p.store.name}${p.store.city ? ` — ${p.store.city}` : ""}`,
    province: p.store.province || "—",
    price: p.price,
    regular_price: p.regular_price,
    on_sale: p.on_sale,
    in_stock: p.in_stock,
    last_scraped_at: p.last_scraped_at,
  }));

  return (
    <Table
      size="small"
      loading={isLoading}
      pagination={false}
      dataSource={rows}
      columns={[
        { title: "Store", dataIndex: "store", key: "store", width: 280 },
        { title: "Province", dataIndex: "province", key: "province", width: 100 },
        {
          title: "Price",
          dataIndex: "price",
          key: "price",
          align: "right" as const,
          render: (v: string, row: any) => (
            <span className={`price-badge ${row.on_sale ? "sale" : ""}`}>${v}</span>
          ),
        },
        {
          title: "Regular",
          dataIndex: "regular_price",
          key: "regular_price",
          align: "right" as const,
          render: (v: string | null) => (v ? `$${v}` : "—"),
        },
        {
          title: "Status",
          dataIndex: "on_sale",
          key: "on_sale",
          render: (_: any, row: any) => (
            <>
              {row.on_sale && <Tag color="green">On Sale</Tag>}
              {row.in_stock ? <Tag color="blue">In Stock</Tag> : <Tag color="red">Out of Stock</Tag>}
            </>
          ),
        },
      ]}
    />
  );
}
