"""
Top level script. Calls other functions that generate datasets that this script then creates in HDX.

"""

import logging
from os import environ
from os.path import join

from hdx.api.configuration import Configuration
from hdx.data.dataset import Dataset
from hdx.facades.infer_arguments import facade
from hdx.utilities.downloader import Download
from hdx.utilities.path import progress_storing_tempdir, script_dir_plus_file

from hdx.scraper.geoboundaries._version import __version__
from hdx.scraper.geoboundaries.pipeline import (
    generate_dataset,
    get_data,
    get_release,
    unchanged,
)

logger = logging.getLogger(__name__)

_LOOKUP = "hdx-ext-scraper-geoboundaries"
_UPDATED_BY_SCRIPT = "HDX Scraper: geoBoundaries"


def main(start: str = "RESET", only: str = "") -> None:
    """Generate datasets and create them in HDX

    Args:
        start: ISO3 to start from. Defaults to starting from the beginning.
        only: Only process this ISO3. Defaults to all countries.

    Returns:
        None
    """
    logger.info(f"##### {_LOOKUP} version {__version__} ####")
    environ["WHERETOSTART"] = start if start == "RESET" else f"iso3={start}"
    configuration = Configuration.read()
    with Download() as downloader:
        release, snapshot_id = get_release(
            downloader, configuration["availability_url"]
        )
        logger.info(f"Release: {release}, snapshot: {snapshot_id}")
        admin_boundaries = get_data(downloader, configuration["url"])
        if any(
            snapshot_id not in boundaryinfo["gjDownloadURL"]
            for boundaries in admin_boundaries.values()
            for boundaryinfo in boundaries
        ):
            raise ValueError(
                f"Layer metadata does not match snapshot {snapshot_id}: "
                "a new release was probably published mid-run, rerun"
            )
        countries = [
            {"iso3": x}
            for x in sorted(admin_boundaries)
            if not only or x == only.upper()
        ]
        logger.info(f"Number of countries to upload: {len(countries)}")
        for info, country in progress_storing_tempdir(_LOOKUP, countries, "iso3"):
            countryiso3 = country["iso3"]
            country_admin_boundaries = admin_boundaries[countryiso3]
            _, dataset, resource_names, provenance = generate_dataset(
                countryiso3, country_admin_boundaries, release
            )
            if dataset:
                dataset.update_from_yaml(
                    script_dir_plus_file(
                        join("config", "hdx_dataset_static.yaml"), main
                    )
                )
                dataset["notes"] = f"{provenance}  \n  \n{dataset['notes']}"
                if unchanged(Dataset.read_from_hdx(dataset["name"]), dataset):
                    logger.info(
                        f"{dataset['name']}: metadata and resources unchanged, skipping"
                    )
                    continue
                dataset.create_in_hdx(
                    remove_additional_resources=True,
                    updated_by_script=_UPDATED_BY_SCRIPT,
                    batch=info["batch"],
                )
                existing_order = [x["name"] for x in dataset.get_resources()]
                if existing_order != resource_names:
                    sorted_resources = sorted(
                        dataset.get_resources(),
                        key=lambda x: resource_names.index(x["name"]),
                    )
                    dataset.reorder_resources([x["id"] for x in sorted_resources])


if __name__ == "__main__":
    facade(
        main,
        user_agent=_LOOKUP,
        project_config_yaml=script_dir_plus_file(
            join("config", "project_configuration.yaml"), main
        ),
    )
