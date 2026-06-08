import { useQuery } from "@tanstack/react-query";
import {
  Button,
  Card,
  Input,
  InputNumber,
  Select,
  Space,
  Switch,
  Tooltip,
  Popconfirm,
  App,
} from "antd";
import {
  DeleteOutlined,
  SaveOutlined,
  StarFilled,
  StarOutlined,
} from "@ant-design/icons";
import { useEffect, useState } from "react";
import {
  filtersApi,
  productsApi,
  storesApi,
} from "../api/endpoints";
import type { ProductFilters, ProductType, SavedFilter } from "../api/types";

interface Props {
  value: ProductFilters;
  onChange: (next: ProductFilters) => void;
}

const PRODUCT_TYPE_OPTIONS: { value: ProductType; label: string }[] = [
  { value: "clearance", label: "Clearance" },
  { value: "sale", label: "Sale" },
  { value: "regular", label: "Regular" },
];

const asinStatusValue = (v: boolean | undefined) =>
  v === true ? "has" : v === false ? "missing" : undefined;

const asinStatusFromSelection = (v: string | undefined) =>
  v === "has" ? true : v === "missing" ? false : undefined;

export default function ProductFiltersBar({ value, onChange }: Props) {
  const { message } = App.useApp();
  const [presetName, setPresetName] = useState("");
  const { data: categories = [] } = useQuery({
    queryKey: ["categories"],
    queryFn: productsApi.categories,
  });
  const { data: brands = [] } = useQuery({
    queryKey: ["brands"],
    queryFn: productsApi.brands,
  });
  const { data: stores = [] } = useQuery({
    queryKey: ["stores"],
    queryFn: storesApi.list,
  });
  const { data: presets = [], refetch: refetchPresets } = useQuery({
    queryKey: ["filter-presets"],
    queryFn: filtersApi.list,
  });

  useEffect(() => {
    const def = presets.find((p) => p.is_default);
    if (def && Object.keys(value).length === 0) {
      onChange(def.filter_config || {});
    }
  }, [presets]); // eslint-disable-line react-hooks/exhaustive-deps

  const set = <K extends keyof ProductFilters>(k: K, v: ProductFilters[K]) =>
    onChange({ ...value, [k]: v });

  const applyPreset = (p: SavedFilter) => onChange(p.filter_config || {});

  const handleSavePreset = async () => {
    if (!presetName.trim()) {
      message.warning("Give the preset a name first.");
      return;
    }
    try {
      await filtersApi.create({
        name: presetName.trim(),
        filter_config: value,
        is_default: false,
      });
      message.success("Filter preset saved.");
      setPresetName("");
      refetchPresets();
    } catch (e: any) {
      message.error(e.message);
    }
  };

  const handleSetDefault = async (id: number) => {
    await filtersApi.setDefault(id);
    refetchPresets();
    message.success("Default preset updated.");
  };

  const handleDeletePreset = async (id: number) => {
    await filtersApi.remove(id);
    refetchPresets();
    message.success("Preset deleted.");
  };

  return (
    <Card size="small" style={{ marginBottom: 16 }}>
      <Space wrap size={[8, 8]}>
        <Input.Search
          placeholder="Search name / SKU"
          allowClear
          style={{ width: 240 }}
          value={value.search || ""}
          onChange={(e) => set("search", e.target.value || undefined)}
        />
        <Select
          placeholder="Type"
          allowClear
          style={{ width: 140 }}
          value={value.product_type}
          options={PRODUCT_TYPE_OPTIONS}
          onChange={(v) => set("product_type", (v as ProductType) || undefined)}
        />
        <Select
          placeholder="Category"
          allowClear
          style={{ width: 180 }}
          value={value.category}
          options={categories.map((c) => ({ value: c, label: c }))}
          onChange={(v) => set("category", v || undefined)}
        />
        <Select
          placeholder="Brand"
          allowClear
          style={{ width: 180 }}
          value={value.brand}
          options={brands.map((b) => ({ value: b, label: b }))}
          onChange={(v) => set("brand", v || undefined)}
        />
        <Select
          mode="multiple"
          placeholder="Exclude brands"
          style={{ minWidth: 220 }}
          value={value.exclude_brands || []}
          options={brands.map((b) => ({ value: b, label: b }))}
          onChange={(v) => set("exclude_brands", v)}
          maxTagCount="responsive"
        />
        <InputNumber
          placeholder="Min $"
          min={0}
          value={value.min_price}
          onChange={(v) => set("min_price", v ?? undefined)}
        />
        <InputNumber
          placeholder="Max $"
          min={0}
          value={value.max_price}
          onChange={(v) => set("max_price", v ?? undefined)}
        />
        <Select
          mode="multiple"
          placeholder="Stores"
          style={{ minWidth: 220 }}
          value={value.store_ids || []}
          options={stores.map((s) => ({
            value: s.id,
            label: `${s.name}${s.city ? ` — ${s.city}` : ""}`,
          }))}
          onChange={(v) => set("store_ids", v)}
          maxTagCount="responsive"
        />
        <Tooltip title="Show only sale items">
          <Space>
            <Switch
              checked={!!value.on_sale}
              onChange={(v) => set("on_sale", v || undefined)}
            />
            <span>On sale</span>
          </Space>
        </Tooltip>
        <Select
          placeholder="ASIN (.com)"
          allowClear
          style={{ width: 160 }}
          value={asinStatusValue(value.has_asin_com)}
          options={[
            { value: "has", label: "Has .com ASIN" },
            { value: "missing", label: "Missing .com ASIN" },
          ]}
          onChange={(v) => set("has_asin_com", asinStatusFromSelection(v))}
        />
        <Select
          placeholder="ASIN (.ca)"
          allowClear
          style={{ width: 160 }}
          value={asinStatusValue(value.has_asin_ca)}
          options={[
            { value: "has", label: "Has .ca ASIN" },
            { value: "missing", label: "Missing .ca ASIN" },
          ]}
          onChange={(v) => set("has_asin_ca", asinStatusFromSelection(v))}
        />
        <Tooltip title="Include hidden / excluded SKUs in the results">
          <Space>
            <Switch
              checked={!!value.include_hidden}
              onChange={(v) => set("include_hidden", v || undefined)}
            />
            <span>Show hidden</span>
          </Space>
        </Tooltip>
        <Button onClick={() => onChange({})}>Reset</Button>
      </Space>

      <div
        style={{
          marginTop: 12,
          display: "flex",
          gap: 8,
          flexWrap: "wrap",
          alignItems: "center",
        }}
      >
        <strong>Saved presets:</strong>
        {presets.map((p) => (
          <Space.Compact key={p.id}>
            <Button size="small" onClick={() => applyPreset(p)}>
              {p.name}
            </Button>
            <Tooltip title={p.is_default ? "Default preset" : "Set as default"}>
              <Button
                size="small"
                icon={p.is_default ? <StarFilled /> : <StarOutlined />}
                onClick={() => handleSetDefault(p.id)}
              />
            </Tooltip>
            <Popconfirm
              title="Delete this preset?"
              onConfirm={() => handleDeletePreset(p.id)}
            >
              <Button size="small" danger icon={<DeleteOutlined />} />
            </Popconfirm>
          </Space.Compact>
        ))}
        <Input
          placeholder="Preset name"
          size="small"
          style={{ width: 160 }}
          value={presetName}
          onChange={(e) => setPresetName(e.target.value)}
        />
        <Button size="small" icon={<SaveOutlined />} onClick={handleSavePreset}>
          Save current
        </Button>
      </div>
    </Card>
  );
}
