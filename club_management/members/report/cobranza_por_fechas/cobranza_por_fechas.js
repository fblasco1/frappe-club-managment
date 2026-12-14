// Copyright (c) 2026, fblasco1 and contributors
// For license information, please see license.txt

function export_cobranza_por_fechas(report, file_format) {
	const filters = report.get_values ? report.get_values() : report.get_filter_values();
	open_url_post(
		"/api/method/club_management.members.api.cobranza_desk.export_recaudacion_por_concepto",
		{
			filters: JSON.stringify(filters || {}),
			file_format: file_format,
		}
	);
}

const TIPO_GROUP_ORDER = {
	actividad: 0,
	sin_actividad: 1,
};

const TIPO_GROUP_LABELS = {
	actividad: __("Cargos asociados a actividad"),
	sin_actividad: __("Cargos no asociados a actividad"),
};

function tipo_cobranza_options() {
	return [
		{
			value: "Arancel",
			label: __("Arancel deportivo"),
			description: __("Aranceles de actividades (deportes, colonia, gimnasio, etc.)"),
			group: "actividad",
		},
		{
			value: "CTO COMP",
			label: __("CTO COMP"),
			description: __("Cuotas complementarias"),
			group: "actividad",
		},
		{
			value: "Federativa",
			label: __("Federativa"),
			description: __("Cuotas federativas"),
			group: "actividad",
		},
		{
			value: "Cuota",
			label: __("Cuota"),
			description: __("Cuotas sociales"),
			group: "sin_actividad",
		},
		{
			value: "Otro",
			label: __("Otro"),
			description: __("Otros conceptos / mora"),
			group: "sin_actividad",
		},
	];
}

function patch_tipo_multiselect_groups(filter) {
	if (!filter || filter.__club_tipo_groups_patched) {
		return;
	}
	filter.__club_tipo_groups_patched = true;

	filter.set_selectable_items = function (options) {
		const list = (options || []).slice().sort((a, b) => {
			const ga = TIPO_GROUP_ORDER[a.group] ?? 99;
			const gb = TIPO_GROUP_ORDER[b.group] ?? 99;
			if (ga !== gb) {
				return ga - gb;
			}
			return String(a.label || a.value).localeCompare(String(b.label || b.value));
		});

		let html = "";
		let last_group = null;
		for (const option of list) {
			const group = option.group || "";
			if (group && group !== last_group) {
				const title = TIPO_GROUP_LABELS[group] || group;
				html += `<li class="club-multiselect-group" aria-hidden="true">
					${frappe.utils.escape_html(title)}
				</li>`;
				last_group = group;
			}
			const encoded_value = encodeURIComponent(option.value);
			const selected = this.values.includes(option.value) ? "selected" : "";
			html += `<li class="selectable-item ${selected}" data-value="${encoded_value}">
				<div>
					<strong>${frappe.utils.escape_html(option.label || option.value)}</strong>
					<div class="small">${frappe.utils.escape_html(option.description || "")}</div>
				</div>
				<div class="multiselect-check">${frappe.utils.icon("tick", "xs")}</div>
			</li>`;
		}
		if (!html) {
			html = `<li class="text-muted">${__("No values to show")}</li>`;
		}
		this.$list_wrapper.find(".selectable-items").html(html);
		this.highlighted = -1;
	};
}

frappe.query_reports["Cobranza por fechas"] = {
	filters: [
		{
			fieldname: "fecha_desde",
			label: __("Desde"),
			fieldtype: "Date",
			default: frappe.datetime.month_start(),
			reqd: 1,
		},
		{
			fieldname: "fecha_hasta",
			label: __("Hasta"),
			fieldtype: "Date",
			default: frappe.datetime.get_today(),
			reqd: 1,
		},
		{
			fieldname: "periodo_cobro",
			label: __("Período deuda (MM/YYYY)"),
			fieldtype: "Data",
		},
		{
			fieldname: "agrupacion",
			label: __("Tipo"),
			fieldtype: "MultiSelectList",
			description: __(
				"Vacío = todos. Elegí solo cargos de actividad para excluir cuotas/mora."
			),
			get_data() {
				return tipo_cobranza_options();
			},
		},
		{
			fieldname: "solo_cuotas_sociales",
			label: __("Solo cuotas sociales"),
			fieldtype: "Check",
			default: 0,
			hidden: 1,
		},
		{
			fieldname: "medio_pago",
			label: __("Medios de pago"),
			fieldtype: "MultiSelectList",
			options: "Mode of Payment",
			get_data(txt) {
				return frappe.db.get_link_options("Mode of Payment", txt);
			},
		},
		{
			fieldname: "actividades",
			label: __("Actividades"),
			fieldtype: "MultiSelectList",
			options: "Actividad",
			description: __(
				"Ej. total sin Colonia: resto de actividades y Tipo vacío. Solo Colonia: Colonia + Tipo Arancel."
			),
			get_data(txt) {
				return frappe.db.get_link_options("Actividad", txt);
			},
		},
		{
			fieldname: "grupos",
			label: __("Grupos"),
			fieldtype: "MultiSelectList",
			options: "Grupo Actividad",
			get_data(txt) {
				const actividades = frappe.query_report.get_filter_value("actividades") || [];
				const filters = actividades.length ? { actividad: ["in", actividades] } : {};
				return frappe.db.get_link_options("Grupo Actividad", txt, filters);
			},
		},
	],
	tree: true,
	initial_depth: 0,
	formatter(value, row, column, data, default_formatter) {
		const formatted = default_formatter(value, row, column, data);
		if (data && (data.is_total_group || data.is_total_header)) {
			return `<strong>${formatted}</strong>`;
		}
		return formatted;
	},
	onload(report) {
		report.page.wrapper
			.find(".multiselect-list .select-all-options")
			.text(__("Todas"));
		const tipo = report.get_filter("agrupacion", false);
		if (tipo) {
			patch_tipo_multiselect_groups(tipo);
		}
		report.page.add_inner_button(__("Exportar Excel"), () => {
			export_cobranza_por_fechas(report, "Excel");
		});
		report.page.add_inner_button(__("Exportar PDF"), () => {
			export_cobranza_por_fechas(report, "PDF");
		});
	},
};
