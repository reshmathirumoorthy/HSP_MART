"use client";

import { ArrowUpDown } from "lucide-react";
import type { SortOption } from "@/data/products";
import { sortOptions } from "@/data/products";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

type Props = {
  value: SortOption;
  onChange: (value: SortOption) => void;
};

export function ProductSort({ value, onChange }: Props) {
  return (
    <Select value={value} onValueChange={(next) => onChange(next as SortOption)}>
      <SelectTrigger
        aria-label="Sort products"
        className="!h-[2.95rem] w-full sm:w-auto min-w-[13.5rem] gap-2 !rounded-none border !border-[#D8BC83]/35 !bg-[#160D08] px-4 !text-[0.68rem] !font-semibold tracking-[0.12em] uppercase !text-[#F3E8D6] shadow-none hover:!border-[#D8BC83] hover:!bg-[#24150D] focus-visible:ring-1 focus-visible:ring-[#D8BC83]/45 [&_svg]:!text-[#D8BC83]"
      >
        <ArrowUpDown className="size-3.5 text-[#D8BC83]" />
        <span className="text-[#B9A994] normal-case tracking-normal font-medium">Sort</span>
        <SelectValue />
      </SelectTrigger>
      <SelectContent
        position="popper"
        align="end"
        className="!rounded-none border !border-[#D8BC83]/35 !bg-[#1D120B] p-1 shadow-[0_18px_40px_rgba(0,0,0,0.65)]"
      >
        {sortOptions.map((option) => (
          <SelectItem
            key={option.key}
            value={option.key}
            className="cursor-pointer !rounded-none py-2.5 pr-8 pl-3 text-[0.8rem] !text-[#E8DCC8] focus:!bg-[#2B1C15] focus:!text-[#D8BC83] [&_svg]:!text-[#D8BC83]"
          >
            {option.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}
