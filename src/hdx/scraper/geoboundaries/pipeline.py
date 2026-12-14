"""
CODS:
-----

Generates urls from the geoBoundaries website.

"""

import logging
import re

from hdx.data.dataset import Dataset
from hdx.data.hdxobject import HDXError
from hdx.data.resource import Resource
from hdx.location.country import Country
from hdx.utilities.dictandlist import dict_of_lists_add
from hdx.utilities.url import get_filename_from_url

logger = logging.getLogger(__name__)


def get_release(downloader, url):
    """Return the release label (e.g. "geoBoundaries gbOpen 8.0") and snapshot ID of the
    current release from the catalog availability endpoint."""
    downloader.download(url)
    current_release = downloader.get_json()["currentRelease"]
    return f"geoBoundaries gbOpen {current_release['version']}", current_release[
        "snapshotId"
    ]


def get_data(downloader, url):
    downloader.download(url)
    admin_boundaries = {}
    ignored_countries = set()
    for boundaryinfo in downloader.get_json():
        if boundaryinfo["worldBankIncomeGroup"] in (
            "High-income Countries",
            "No income group available",
        ):
            ignored_countries.add(boundaryinfo["boundaryName"])
            continue
        countryiso3 = boundaryinfo["boundaryISO"]
        dict_of_lists_add(admin_boundaries, countryiso3, boundaryinfo)
    logger.info(
        f"Ignoring high income/no income available countries: {', '.join(sorted(ignored_countries))}"
    )
    return admin_boundaries


def get_name_url(url):
    return get_filename_from_url(url), url


def generate_dataset(countryiso3, admin_boundaries, release=None):
    countryname = Country.get_country_name_from_iso3(countryiso3)
    title = f"{countryname} - geoBoundaries Subnational Administrative Boundaries"
    logger.info(f"Creating dataset: {title}")
    name = f"{countryiso3.lower()}-geoboundaries-subnational-administrative-boundaries"
    dataset = Dataset({"name": name, "title": title})
    try:
        dataset.add_country_location(countryiso3)
    except HDXError as e:
        logger.error(f"{title} has a problem! {e}")
        return None, None, None, None
    dataset.set_maintainer("0ec5ff66-dc01-4087-bb82-1d01f3b1c1ce")
    dataset.set_organization("8be95204-f453-4b66-a4f6-dbe84cb0bdee")
    dataset.set_expected_update_frequency("As needed")
    dataset.add_tags(["administrative boundaries-divisions", "geodata", "gazetteer"])

    sources = []
    dataset_years = set()
    resource_names = []
    provenance = []

    def add_resource(admin_boundary, key, description, filetype="geojson"):
        name, url = get_name_url(admin_boundary[key])
        resource = Resource({"name": name, "url": url, "description": description})
        resource.set_format(filetype)
        resource_names.append(name)
        dataset.add_update_resource(resource)

    all_hdx = True
    boundarytypes = []
    for admin_boundary in sorted(admin_boundaries, key=lambda x: x["boundaryType"]):
        if "data.humdata.org" not in admin_boundary["boundarySourceURL"]:
            all_hdx = False
        dataset_years.update(
            re.findall(r"\d{4}", admin_boundary["boundaryYearRepresented"])
        )
        source = admin_boundary["boundarySource"]
        sources.append(source)
        boundarytype = admin_boundary["boundaryType"]
        year = admin_boundary["boundaryYearRepresented"]
        license_ = admin_boundary["boundaryLicense"]
        license_source = admin_boundary["licenseSource"]
        provenance.append(
            f"* **{boundarytype}**: source {source}; year represented {year}; "
            f"license {license_} ([license source]({license_source}))"
        )
        boundarytypes.append(boundarytype)
        level = f"administrative level {boundarytype[-1]} ({boundarytype})"
        details = f". Source: {source}. Year represented: {year}. License: {license_}."
        add_resource(
            admin_boundary,
            "simplifiedGeometryGeoJSON",
            f"Simplified GeoJSON {level} boundaries for {countryname}{details}",
        )
        add_resource(
            admin_boundary,
            "gjDownloadURL",
            f"GeoJSON {level} boundaries for {countryname}{details}",
        )
        add_resource(
            admin_boundary,
            "tjDownloadURL",
            f"TopoJSON {level} boundaries for {countryname}{details}",
            "topojson",
        )
        add_resource(
            admin_boundary,
            "staticDownloadLink",
            f"All formats (ZIP) {level} boundaries for {countryname}, including shapefile, GeoJSON and TopoJSON{details}",
            "shp",
        )
    if all_hdx:
        logger.info(
            f"Ignoring {countryname} as data for all admin levels comes from HDX!"
        )
        return None, None, None, None
    if boundarytypes == ["ADM0"]:
        dataset.set_subnational(False)
    else:
        dataset.set_subnational(True)
    dataset_years = sorted(dataset_years)
    dataset.set_time_period_year_range(dataset_years[0], dataset_years[-1])
    source_parts = {x.strip() for source in sources for x in source.split(",")}
    dataset["dataset_source"] = ", ".join(
        ["geoBoundaries", *sorted(source_parts - {"geoBoundaries"})]
    )
    dataset["license_other"] = (
        "CC BY compatible or ODbL, depending on the layer. "
        "See the dataset description for the license of each administrative level."
    )
    notes = (
        f"This dataset contains the following administrative boundaries: {', '.join(boundarytypes)}.  \n  \n"
        + (f"Release: {release}.  \n  \n" if release else "")
        + "Source, year and license by level:\n\n"
        + "\n".join(provenance)
    )
    return boundarytypes, dataset, resource_names, notes


def _comparable(dataset):
    """Metadata fields we set, normalised so HDX-added sub-fields don't cause differences."""
    data = {}
    for key, value in dataset.data.items():
        if key in ("resources", "id"):
            continue
        if key in ("tags", "groups"):
            value = sorted(x["name"] for x in value)
        data[key] = value
    data["resources"] = sorted(
        (x["name"], x["url"], x["description"], x["format"].lower())
        for x in dataset.get_resources()
    )
    return data


def unchanged(existing_dataset, dataset):
    """Return True if every field we set (metadata and resources) already matches the
    existing HDX dataset. Fields HDX adds that we don't set are ignored."""
    if not existing_dataset:
        return False
    new = _comparable(dataset)
    old = _comparable(existing_dataset)
    return all(old.get(key) == value for key, value in new.items())
