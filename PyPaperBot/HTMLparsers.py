# -*- coding: utf-8 -*-
"""
Created on Sun Jun  7 11:59:42 2020

@author: Vito
"""

import re

from bs4 import BeautifulSoup


def schoolarParser(html):
    """
    Improved Google Scholar parser that handles modern HTML structure (2024/2025)
    Tries multiple selectors and extraction methods for better compatibility
    """

    result = []
    soup = BeautifulSoup(html, "html.parser")

    # Check for blocking/CAPTCHA first
    if any(
        keyword in html.lower()
        for keyword in [
            "captcha",
            "blocked",
            "unusual traffic",
            "verify you are not a robot",
        ]
    ):
        print("WARNING: Google Scholar may be blocking requests (CAPTCHA detected)")
        return result

    # Try multiple selectors since Google Scholar structure changes frequently
    selectors_to_try = [
        "div.gs_r.gs_or.gs_scl",  # Original 2020 selector
        "div.gs_r",  # Simplified - just gs_r class
        "div[class*='gs_r']",  # Any div containing gs_r in class
        "div.gs_ri",  # Alternative class name used sometimes
        "div[data-lid]",  # Data-based selection (Scholar uses data-lid)
        ".gs_or",  # Just organic result class
        "[data-rp]",  # Another data attribute Scholar uses
    ]

    elements = []
    selector_used = None

    # Try each selector until we find elements
    for selector in selectors_to_try:
        try:
            elements = soup.select(selector)
            if elements:
                selector_used = selector
                print(f"Found {len(elements)} elements using selector: {selector}")
                break
        except Exception:
            continue

    # If no elements found with standard selectors, try broader search
    if not elements:
        print("No elements found with standard selectors. Trying broader search...")
        # Look for divs that contain both h3 and links (likely paper entries)
        all_divs = soup.find_all("div")
        elements = []
        for div in all_divs:
            if div.find("h3") and div.find("a"):
                # Additional check: make sure it looks like a Scholar result
                div_text = div.get_text().lower()
                if any(
                    keyword in div_text
                    for keyword in ["cited by", "pdf", "scholar", "author"]
                ):
                    elements.append(div)
        print(f"Broader search found {len(elements)} potential elements")

    if not elements:
        print("No paper elements found in HTML")
        return result

    # Process each potential paper element
    for i, element in enumerate(elements):
        try:
            if not isBook(element):
                title = None
                link = None
                link_pdf = None
                cites = None
                year = None
                authors = None

                # === TITLE EXTRACTION (Multiple Methods) ===
                title_found = False

                # Method 1: Original h3.gs_rt approach
                for h3 in element.find_all("h3", class_="gs_rt"):
                    for a in h3.find_all("a"):
                        if not title_found:
                            title = a.get_text().strip()
                            link = a.get("href")
                            title_found = True
                            break

                # Method 2: Any h3 with a link
                if not title_found:
                    for h3 in element.find_all("h3"):
                        for a in h3.find_all("a"):
                            if not title_found:
                                text = a.get_text().strip()
                                href = a.get("href")
                                # Make sure it's not a utility link
                                if (
                                    text
                                    and len(text) > 10
                                    and href
                                    and not any(
                                        skip in text.lower()
                                        for skip in [
                                            "cited by",
                                            "[pdf]",
                                            "related articles",
                                            "all versions",
                                        ]
                                    )
                                ):
                                    title = text
                                    link = href
                                    title_found = True
                                    break

                # Method 3: Look for the main paper link (usually the longest meaningful link)
                if not title_found:
                    candidate_links = []
                    for a in element.find_all("a"):
                        text = a.get_text().strip()
                        href = a.get("href")
                        if (
                            text
                            and len(text) > 15
                            and href
                            and not any(
                                skip in text.lower()
                                for skip in [
                                    "cited by",
                                    "[pdf]",
                                    "related articles",
                                    "all versions",
                                    "save",
                                    "cite",
                                ]
                            )
                        ):
                            candidate_links.append((len(text), text, href))

                    if candidate_links:
                        # Take the longest text as it's likely the paper title
                        candidate_links.sort(reverse=True)
                        title = candidate_links[0][1]
                        link = candidate_links[0][2]
                        title_found = True

                # === CITATIONS AND PDF EXTRACTION ===
                for a in element.find_all("a"):
                    a_text = a.get_text()

                    # Citations - handle different formats
                    if "cited by" in a_text.lower():
                        try:
                            # Try different citation formats
                            cite_patterns = [
                                r"cited by (\d+)",  # "Cited by 123"
                                r"(\d+) cit",  # "123 citations"
                                r"cites: (\d+)",  # "Cites: 123"
                            ]
                            for pattern in cite_patterns:
                                match = re.search(pattern, a_text.lower())
                                if match:
                                    cites = int(match.group(1))
                                    break
                        except (ValueError, AttributeError):
                            pass

                    # PDF links - handle different formats
                    if any(
                        pdf_indicator in a_text.lower()
                        for pdf_indicator in ["[pdf]", "pdf", "download"]
                    ):
                        href = a.get("href")
                        if href:
                            link_pdf = href

                # === AUTHOR AND YEAR EXTRACTION ===
                # Try multiple div classes that might contain author info
                author_div_classes = ["gs_a", "gs_gray", "gs_green"]

                for class_name in author_div_classes:
                    divs = element.find_all("div", class_=class_name)
                    for div in divs:
                        div_text = div.get_text().replace("\u00a0", " ").strip()

                        if not div_text:
                            continue

                        # Method 1: Standard "Author - Year - Source" format
                        try:
                            parts = div_text.split(" - ")
                            if len(parts) >= 2:
                                potential_authors = parts[0].strip()
                                source_and_year = parts[1].strip()

                                # Extract authors (check for ellipsis)
                                if potential_authors and not potential_authors.endswith(
                                    "\u2026",
                                ):
                                    authors = potential_authors.replace(", ", ";")

                                # Extract year from source_and_year
                                year_match = re.search(
                                    r"\b(19|20)\d{2}\b",
                                    source_and_year,
                                )
                                if year_match:
                                    year_candidate = int(year_match.group())
                                    if 1000 <= year_candidate <= 3000:
                                        year = str(year_candidate)
                                break
                        except (ValueError, IndexError):
                            pass

                        # Method 2: Look for year anywhere in the div
                        if not year:
                            year_matches = re.findall(r"\b(19|20)\d{2}\b", div_text)
                            for year_match in year_matches:
                                year_candidate = int(year_match)
                                if 1000 <= year_candidate <= 3000:
                                    year = str(year_candidate)
                                    break

                        # Method 3: Extract authors from beginning of text
                        if not authors and div_text:
                            # Look for author-like text (names with commas, before year)
                            author_match = re.match(
                                r"^([^-\d]+?)(?:\s*-|\s*\d{4})",
                                div_text,
                            )
                            if author_match:
                                potential_authors = author_match.group(1).strip()
                                if (
                                    potential_authors
                                    and len(potential_authors) > 3
                                    and not potential_authors.endswith("\u2026")
                                ):
                                    authors = potential_authors.replace(", ", ";")

                    # If we found something, don't try other div classes
                    if authors or year:
                        break

                # === ADD TO RESULTS ===
                # Only add if we found at least a title
                if title and len(title.strip()) > 3:
                    paper_data = {
                        "title": title.strip(),
                        "link": link,
                        "cites": cites,
                        "link_pdf": link_pdf,
                        "year": year,
                        "authors": authors,
                    }
                    result.append(paper_data)
                    # Optional: print progress
                    # print(f"Paper {len(result)}: {title[:50]}...")

        except Exception as e:
            print(f"Error processing element {i}: {str(e)}")
            continue

    print(
        f"Scholar parser completed. Found {len(result)} papers using selector: {selector_used}",
    )
    return result


def isBook(tag):
    result = False
    for span in tag.findAll("span", class_="gs_ct2"):
        if span.text == "[B]":
            result = True
    return result


def getSchiHubPDF(html):
    result = None
    soup = BeautifulSoup(html, "html.parser")

    iframe = soup.find(id="pdf")  # scihub logic
    plugin = soup.find(id="plugin")  # scihub logic
    download_scidb = soup.find(
        "a",
        text=lambda text: text and "Download" in text,
        href=re.compile(r"\.pdf$"),
    )  # scidb logic
    embed_scihub = soup.find("embed")  # scihub logic

    if iframe is not None:
        result = iframe.get("src")

    if plugin is not None and result is None:
        result = plugin.get("src")

    if result is not None and result[0] != "h":
        result = "https:" + result

    if download_scidb is not None and result is None:
        result = download_scidb.get("href")

    if embed_scihub is not None and result is None:
        result = embed_scihub.get("original-url")

    return result


def SciHubUrls(html):
    result = []
    soup = BeautifulSoup(html, "html.parser")

    for ul in soup.findAll("ul"):
        for a in ul.findAll("a"):
            link = a.get("href")
            if link.startswith("https://sci-hub.") or link.startswith(
                "http://sci-hub.",
            ):
                result.append(link)

    return result
