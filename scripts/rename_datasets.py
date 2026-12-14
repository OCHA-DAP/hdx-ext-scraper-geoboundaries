"""
One-off script to rename existing geoBoundaries datasets from the old slugs
(geoboundaries-admin-boundaries-for-india, or -for-ind if already ISO3) to
ind-geoboundaries-subnational-administrative-boundaries, which is what the pipeline now generates.
Dry run by default; defaults to the stage site. Titles are left for the pipeline
to update on its next run.
"""

import logging

from hdx.api.configuration import Configuration
from hdx.data.dataset import Dataset
from hdx.data.hdxobject import HDXError
from hdx.facades.infer_arguments import facade

logger = logging.getLogger(__name__)

_PREFIX = "geoboundaries-admin-boundaries-for-"


def main(execute: bool = False, delete_existing_target: bool = False) -> None:
    """Rename existing geoBoundaries datasets to the new ISO3-first slugs

    Args:
        execute: Make the changes. Defaults to False (dry run).
        delete_existing_target: Delete a dataset already holding the new name (eg. one created by a pipeline run) so the old dataset can be renamed. Defaults to False.

    Returns:
        None
    """
    configuration = Configuration.read()
    mode = "EXECUTE" if execute else "DRY RUN"
    logger.info(f"{mode} on {configuration.get_hdx_site_url()}")
    datasets = Dataset.search_in_hdx(f"name:{_PREFIX}*", rows=1000)
    datasets = [d for d in datasets if d["name"].startswith(_PREFIX)]
    logger.info(f"Found {len(datasets)} datasets starting {_PREFIX}")
    renamed = skipped = 0
    for dataset in datasets:
        old_name = dataset["name"]
        isos = dataset.get_location_iso3s()
        if len(isos) != 1:
            logger.warning(f"Skipping {old_name}: locations {isos}")
            skipped += 1
            continue
        new_name = (
            f"{isos[0].lower()}-geoboundaries-subnational-administrative-boundaries"
        )
        if new_name == old_name:
            continue
        resources = dataset.get_resources()
        datastores = [r["name"] for r in resources if r.get("datastore_active")]
        logger.info(
            f"{old_name} => {new_name}; "
            f"{len(resources)} resources, {len(datastores)} with datastore"
        )
        target = Dataset.read_from_hdx(new_name)
        if target:
            logger.info(f"{new_name} already exists: {target.get_hdx_url()}")
            if not delete_existing_target:
                logger.warning(
                    f"Skipping {old_name}: use --delete-existing-target to delete {new_name}"
                )
                skipped += 1
                continue
        if not execute:
            action = "delete existing target, then " if target else ""
            logger.info(f"Would {action}rename {old_name}")
            continue
        try:
            if target:
                target.delete_from_hdx()
                logger.info(f"Deleted {new_name}")
            dataset["name"] = new_name
            dataset.update_in_hdx(ignore_check=True)
            logger.info(f"Renamed to {dataset.get_hdx_url()}")
            renamed += 1
        except HDXError:
            logger.exception("Failed to rename %s", old_name)
            skipped += 1
    logger.info(f"Renamed {renamed}, skipped {skipped}")


if __name__ == "__main__":
    facade(
        main,
        hdx_site="stage",
        user_agent="hdx-ext-scraper-geoboundaries-rename",
    )
