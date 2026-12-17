import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Field, INPUT } from "../components/ui/Field";
import { getSubmissionTerms, submitBrand } from "../lib/api";
import { vibeLabel } from "../components/profile/labels";
import { AESTHETICS, type BrandSubmission } from "../types";

const MAX_VIBES = 3;

export function SubmitBrandPage() {
  const [vibes, setVibes] = useState<string[]>([]);
  const { data: terms } = useQuery({
    queryKey: ["submission-terms"],
    queryFn: getSubmissionTerms,
    staleTime: Infinity,
  });
  const { mutate, isPending, isSuccess, error } = useMutation({ mutationFn: submitBrand });

  const onSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const text = (name: string) => String(form.get(name) ?? "").trim();
    mutate({
      brand_name: text("brand_name"),
      website: text("website"),
      contact_email: text("contact_email"),
      sells: text("sells") as BrandSubmission["sells"],
      aesthetics: vibes,
      feed_url: text("feed_url") || null,
      about: text("about") || null,
      permission: true,
    });
  };

  if (isSuccess) {
    return (
      <div className="max-w-md mx-auto px-4 pt-40 text-center">
        <h1 className="text-2xl font-bold text-white">Thanks, we&apos;ve got it</h1>
        <p className="text-zinc-400 mt-2">We&apos;ll review your brand and email you before anything goes live.</p>
        <Link to="/brands" className="inline-block mt-6 text-violet-300 hover:text-violet-200">
          Back to Brands
        </Link>
      </div>
    );
  }

  return (
    <div className="max-w-lg mx-auto px-4 pt-20 pb-16">
      <h1 className="text-2xl font-bold text-white">Submit your brand</h1>
      <p className="text-sm text-zinc-400 mt-1 mb-8">
        Get shown to people whose swipes match your style. Every item links to your own shop.
      </p>

      <form onSubmit={onSubmit} className="space-y-5">
        <Field label="Brand name">
          <input name="brand_name" required maxLength={255} className={INPUT} />
        </Field>
        <Field label="Website">
          <input name="website" type="url" required maxLength={2000} placeholder="https://" className={INPUT} />
        </Field>
        <Field label="Contact email" hint="Only used to reply to you. Never shown on the site.">
          <input name="contact_email" type="email" required maxLength={320} className={INPUT} />
        </Field>
        <Field label="You sell">
          <select name="sells" required defaultValue="unisex" className={INPUT}>
            <option value="women">Women&apos;s</option>
            <option value="men">Men&apos;s</option>
            <option value="unisex">Both</option>
          </select>
        </Field>

        <fieldset>
          <legend className="text-sm font-medium text-white">Your style</legend>
          <p className="text-xs text-zinc-400 mt-0.5 mb-2">Up to {MAX_VIBES}, optional</p>
          <div className="flex flex-wrap gap-1.5">
            {AESTHETICS.map((name) => {
              const selected = vibes.includes(name);
              return (
                <button
                  key={name}
                  type="button"
                  aria-pressed={selected}
                  disabled={!selected && vibes.length >= MAX_VIBES}
                  onClick={() => setVibes(selected ? vibes.filter((v) => v !== name) : [...vibes, name])}
                  className={`px-3 py-1 rounded-full text-xs border transition-colors disabled:opacity-40 ${
                    selected
                      ? "bg-violet-700 border-violet-600 text-white"
                      : "bg-zinc-800 border-zinc-700 text-zinc-300 hover:border-zinc-500"
                  }`}
                >
                  {vibeLabel(name)}
                </button>
              );
            })}
          </div>
        </fieldset>

        <Field label="Product feed link" hint="Optional. The Google Shopping feed from your shop works.">
          <input name="feed_url" type="url" maxLength={2000} placeholder="https://" className={INPUT} />
        </Field>
        <Field label="About your brand" hint="Optional">
          <textarea name="about" rows={3} maxLength={1000} className={INPUT} />
        </Field>

        <label className="flex gap-3 text-sm text-zinc-300">
          <input type="checkbox" required className="mt-1 accent-violet-600" />
          <span>{terms?.permission ?? "Loading terms…"}</span>
        </label>

        {error && (
          <p role="alert" className="text-sm text-red-400">
            {error.message.includes("429")
              ? "Too many submissions from here. Try again in an hour."
              : "That didn't send. Check the details and try again."}
          </p>
        )}
        <button
          type="submit"
          disabled={isPending || !terms}
          className="w-full py-3 rounded-full bg-violet-700 text-white font-medium hover:bg-violet-600 transition-colors disabled:opacity-40"
        >
          {isPending ? "Sending…" : "Submit for review"}
        </button>
      </form>
    </div>
  );
}
