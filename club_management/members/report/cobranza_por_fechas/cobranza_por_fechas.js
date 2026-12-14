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
				"Vacío = todos. Cuota y Otro son sin actividad (cuotas/mora); el resto son de actividades."
			),
			get_data() {
				return [
					{
						value: "Cuota",
						description: __("Cuotas sociales (sin actividad)"),
					},
					{
						value: "Arancel",
						description: __("Aranceles de actividades"),
					},
					{
						value: "CTO COMP",
						description: __("Cuotas complementarias de actividades"),
					},
					{
						value: "Federativa",
						description: __("Cuotas federativas de actividades"),
					},
					{
						value: "Otro",
						description: __("Otros / mora (sin actividad)"),
					},
				];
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
				"Ej. total sin Colonia: elegí el resto de actividades y dejá Tipo vacío (incluye cuotas/otros). Solo Colonia: Colonia + Tipo Arancel."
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
		report.page.add_inner_button(__("Exportar Excel"), () => {
			export_cobranza_por_fechas(report, "Excel");
		});
		report.page.add_inner_button(__("Exportar PDF"), () => {
			export_cobranza_por_fechas(report, "PDF");
		});
	},
};
