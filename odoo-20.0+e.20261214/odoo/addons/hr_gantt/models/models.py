from collections import defaultdict

from odoo import api, fields, models
from odoo.fields import Domain

from odoo.addons.resource.models.utils import extract_comodel_domain


class Base(models.AbstractModel):
    _inherit = "base"

    @api.model
    def _get_gantt_data_with_empty(
        self,
        # we need the caller's parent's get_gantt_data to respect inheritance,
        # otherwise, simply using super().get_gantt_data() would call base's
        # get_gantt_data()
        get_gantt_data,
        # all these parameters are the same as the ones passed to get_gantt_data()
        domain, groupby, read_specification, limit,
        offset, unavailability_fields, progress_bar_fields, start_date,
        stop_date, scale,
    ):
        """
        get_gantt_data(), when grouped by a relation field (e.g.: employee_id),
        does not show the records without a relation to self's model (e.g: does
        not show employees that don't have leaves)

        This function is the equivalent to get_gantt_data(), but it keeps the
        records that don't have any relation to self's model
        """
        if not groupby:
            raise ValueError(self.env._("Cannot group by record if no groupby is specified"))
        if not (field := self._fields.get(groupby[-1])) or not field.relational:
            # only relational fields are accepted, as they are the only ones
            # that make sense for this function
            raise ValueError(f"Field in groupby must be a valid relation record, got {groupby}")

        domain = Domain(domain)
        group_field_name = groupby[-1]
        group_model_name = self[group_field_name]._name
        # the parent groups of the empty records are read on the records
        # themselves (e.g.: manager_id > employee_id), through the related
        # field if any (e.g.: manager_id related to employee_id.parent_id)
        related_prefix = f'{group_field_name}.'
        comodel_field_by_parent_groupby = {}
        for parent_field_name in groupby[:-1]:
            # follow the related fields of self until a non-related one (e.g.:
            # field_a related to field_b, related to employee_id.field_c)
            related_path = parent_field_name
            while True:
                first_field_name, dot, remaining_path = related_path.partition('.')
                first_field = self._fields.get(first_field_name)
                if first_field_name == group_field_name or not (first_field and first_field.related):
                    break
                related_path = first_field.related + dot + remaining_path
            comodel_field_by_parent_groupby[parent_field_name] = (
                related_path.removeprefix(related_prefix) if related_path.startswith(related_prefix) else parent_field_name
            )
        if any(comodel_field not in self.env[group_model_name]._fields for comodel_field in comodel_field_by_parent_groupby.values()):
            return get_gantt_data(
                domain, groupby, read_specification, limit=limit, offset=offset,
                unavailability_fields=unavailability_fields,
                progress_bar_fields=progress_bar_fields, start_date=start_date,
                stop_date=stop_date, scale=scale,
            )

        # some domains are implicitly applied in ir.access.csv files, we also
        # need to convert them to be compatible to the comodel
        access_domain = self._access_domain('read')

        # gets the equivalent of passed domain but that can be applied directly
        # onto `group_model_name`
        adapted_domain = extract_comodel_domain(self, domain & access_domain, group_field_name)

        # now that we know the domain that will filter out the grouped field, we
        # can know all the ids of the records that will appear on the page.
        # They are ordered by their parent groups first, so that the records of
        # a group follow each other. A many2one parent group is also ordered by
        # id, as its comodel order may not be unique (e.g.: two jobs with the
        # same sequence): the records of both groups would then be mixed
        parent_orders = [
            f'{comodel_field}, {comodel_field}.id'
            if self.env[group_model_name]._fields[comodel_field].type == 'many2one' else comodel_field
            for comodel_field in comodel_field_by_parent_groupby.values()
        ]
        records_on_page = self.env[group_model_name].search_read(
            adapted_domain, ['id', 'name', *comodel_field_by_parent_groupby.values()], offset=offset, limit=limit,
            order=', '.join([*parent_orders, self.env[group_model_name]._order]),
        )
        record_on_page_ids = [record['id'] for record in records_on_page]

        # gantt_data will be missing the records that don't belong to any record
        # of self (e.g.: employees without leave if `self` is 'hr.leave')
        gantt_data = get_gantt_data(
            domain & Domain(group_field_name, 'in', record_on_page_ids),
            groupby, read_specification,
            unavailability_fields=unavailability_fields,
            progress_bar_fields=progress_bar_fields, start_date=start_date,
            stop_date=stop_date, scale=scale,
        )

        # since the page is incomplete (gantt_data is missing the records that
        # don't belong to any record of self), we should add them manually
        gantt_records_per_related_field_id = defaultdict(list)
        for group in gantt_data['groups']:
            gantt_records_per_related_field_id[group[group_field_name][0]] += group['__record_ids']
        gantt_data['groups'] = [{
            **{parent_field_name: record[comodel_field] for parent_field_name, comodel_field in comodel_field_by_parent_groupby.items()},
            group_field_name: (record['id'], record['name']),
            '__record_ids': gantt_records_per_related_field_id.get(record['id'], []),
        } for record in records_on_page]

        # this should be the total number of records that can be displayed. It's
        # used in the gantt view for "X to Y of Z records", Z being 'length'
        gantt_data['length'] = self.env[group_model_name].search_count(adapted_domain)

        # fields that don't have records have been added manually, so they may
        # be missing their unavailabilities and progress bar. We thus also have
        # to add those manually
        empty_records_ids = [
            record_id for record_id
            in record_on_page_ids
            if record_id not in gantt_records_per_related_field_id
        ]
        if group_field_name in (unavailability_fields or []):
            gantt_data['unavailabilities'][group_field_name].update(self._gantt_unavailability(
                group_field_name,
                empty_records_ids,
                fields.Datetime.from_string(start_date),
                fields.Datetime.from_string(stop_date),
                scale,
            ))
        if group_field_name in (progress_bar_fields or []):
            gantt_data['progress_bars'][group_field_name].update(self._gantt_progress_bar(
                group_field_name,
                empty_records_ids,
                fields.Datetime.from_string(start_date),
                fields.Datetime.from_string(stop_date),
            ))

        return gantt_data
