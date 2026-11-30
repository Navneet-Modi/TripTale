import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { PublicTripStoryView } from "@/components/PublicTripStoryView";
import { getApiBaseUrl, resolveApiAssetUrl, type PublicTripBundleResponse } from "@/lib/api-client";

interface PublicTripPageProps {
  params: Promise<{ slug: string }>;
}

async function fetchPublicBundle(slug: string): Promise<PublicTripBundleResponse | null> {
  try {
    const res = await fetch(
      `${getApiBaseUrl()}/api/v1/sharing/public/${encodeURIComponent(slug)}`,
      { cache: "no-store" },
    );
    if (!res.ok) {
      return null;
    }
    return (await res.json()) as PublicTripBundleResponse;
  } catch {
    return null;
  }
}

export async function generateMetadata({ params }: PublicTripPageProps): Promise<Metadata> {
  const { slug } = await params;
  const bundle = await fetchPublicBundle(slug);
  if (!bundle) {
    return {
      title: "TripTale Story Not Found",
    };
  }

  const title = bundle.share.og_title || `${bundle.trip.title} — TripTale`;
  const description =
    bundle.share.og_description ||
    bundle.trip.description ||
    `Explore ${bundle.trip.title} by ${bundle.owner_name} on TripTale.`;
  const ogImage = resolveApiAssetUrl(
    bundle.trip.cover_display_url || bundle.trip.cover_thumb_url,
  );

  return {
    title,
    description,
    openGraph: {
      title,
      description,
      type: "article",
      ...(ogImage ? { images: [{ url: ogImage }] } : {}),
    },
    twitter: {
      card: ogImage ? "summary_large_image" : "summary",
      title,
      description,
      ...(ogImage ? { images: [ogImage] } : {}),
    },
  };
}

export default async function PublicTripPage({ params }: PublicTripPageProps) {
  const { slug } = await params;
  const bundle = await fetchPublicBundle(slug);
  if (!bundle) {
    notFound();
  }
  return <PublicTripStoryView bundle={bundle} slug={slug} />;
}
