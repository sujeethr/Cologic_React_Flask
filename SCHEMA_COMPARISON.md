# Schema comparison: live vs local

Generated 2026-11-28. **Bold** = table mirrored by Total Sync (inventory schema).

> Live is read with a read-only user. Schemas `admin`, `cms`, `contents`, `public`, `ai` show as not on live — that user may simply lack access to them, so ❌ there means *not visible*, not necessarily *missing*.

## inventory (42 tables, 15 identical)

| Table Name | in-remote? | in-local? | additional cols in remote | additional cols in local |
|---|:-:|:-:|---|---|
| appusers | ❌ | ✅ | — | — |
| brand_contracts | ❌ | ✅ | — | — |
| brandpricelist | ✅ | ✅ | brand_name, service_item_name | city_id, contract_reference, created_at, created_by, from_date, to_date, updated_at, updated_by |
| **brands** | ✅ | ✅ | min_shelf_life_pct | active |
| brandstoremapping | ✅ | ✅ | — | — |
| **cities** | ✅ | ✅ | — | country, is_active, state |
| city_own_warehouses | ✅ | ❌ | — | — |
| **city_trip_dates** | ✅ | ✅ | — | — |
| citypricelist | ✅ | ✅ | — | created_at, created_by, from_date, is_active, to_date, updated_at, updated_by |
| deliveryexceptions | ✅ | ❌ | — | — |
| file_dumps | ✅ | ✅ | created_date, date_source, doc_type, engine, error_text, profile_code, source, supplier_name, uploaded_by, validation_status | — |
| **inventories** | ✅ | ✅ | — | — |
| **inventoryjournal** | ✅ | ✅ | — | — |
| **order_counter** | ✅ | ✅ | — | — |
| **orderjournal** | ✅ | ✅ | — | — |
| **primaryattachmentmaps** | ✅ | ✅ | — | — |
| **primaryorderdetails** | ✅ | ✅ | — | — |
| primaryorderdetails_deleted | ✅ | ❌ | — | — |
| primaryorderinvoices | ✅ | ❌ | — | — |
| **primaryorders** | ✅ | ✅ | — | — |
| **products** | ✅ | ✅ | shelf_life_days | — |
| **secondaryattachmentmaps** | ✅ | ✅ | — | — |
| **secondaryorderdetails** | ✅ | ✅ | — | — |
| **secondaryorders** | ✅ | ✅ | ack_no, eway_bill_no, irn | delivered_time |
| servicecategories | ✅ | ✅ | — | created_at, description, is_active |
| serviceitems | ✅ | ✅ | service_category | created_at, is_active |
| settings | ✅ | ✅ | — | — |
| stockauditlines | ✅ | ❌ | — | — |
| stockaudits | ✅ | ❌ | — | — |
| **stores** | ✅ | ✅ | store_type | google_place_id |
| trip_assignments | ❌ | ✅ | — | — |
| **tripplannigs** | ✅ | ✅ | — | — |
| **trips** | ✅ | ✅ | — | trip_status |
| **vehicles** | ✅ | ✅ | branchid, calibrationdate, calibrationexpiry, coolingunit, gpsdeviceid, iotdeviceid, lengthft, make, manufacturingyear, model, reefertype, registrationnumber, status, tempmax, tempmin, tempsensorid, temptarget, vehiclecategory, vendorid | — |
| warehouse_brands | ✅ | ❌ | — | — |
| **warehouseattachmentmaps** | ✅ | ✅ | — | — |
| warehouseorderdetail_reference_maps | ✅ | ❌ | — | — |
| **warehouseorderdetails** | ✅ | ✅ | — | — |
| warehouseordermaps | ✅ | ❌ | — | — |
| **warehouseorders** | ✅ | ✅ | wh_doc_ref_no, wh_remarks | — |
| warehouseordersbackup | ✅ | ❌ | — | — |
| **warehouses** | ✅ | ✅ | channel | latitude, longitude, mapped_warehouse_id |

## admin (15 tables, 0 identical)

Only tables with differences are listed.

| Table Name | in-remote? | in-local? | additional cols in remote | additional cols in local |
|---|:-:|:-:|---|---|
| ClaimLoginMaps | ❌ | ✅ | — | — |
| ClaimSetClaimMaps | ❌ | ✅ | — | — |
| ClaimSetClaimSetMaps | ❌ | ✅ | — | — |
| ClaimSetLoginMaps | ❌ | ✅ | — | — |
| ClaimSets | ❌ | ✅ | — | — |
| ClaimTypes | ❌ | ✅ | — | — |
| Claims | ❌ | ✅ | — | — |
| LoginImageMaps | ❌ | ✅ | — | — |
| LoginRoleMaps | ❌ | ✅ | — | — |
| Logins | ❌ | ✅ | — | — |
| PermissionCultureDatas | ❌ | ✅ | — | — |
| Permissions | ❌ | ✅ | — | — |
| RoleCultureDatas | ❌ | ✅ | — | — |
| RolePermissionMaps | ❌ | ✅ | — | — |
| Roles | ❌ | ✅ | — | — |

## ai (1 tables, 0 identical)

Only tables with differences are listed.

| Table Name | in-remote? | in-local? | additional cols in remote | additional cols in local |
|---|:-:|:-:|---|---|
| ai_prompt | ❌ | ✅ | — | — |

## catalog (3 tables, 3 identical)

All tables identical.

## cms (39 tables, 0 identical)

Only tables with differences are listed.

| Table Name | in-remote? | in-local? | additional cols in remote | additional cols in local |
|---|:-:|:-:|---|---|
| BannerBranchMaps | ❌ | ✅ | — | — |
| BannerStatuses | ❌ | ✅ | — | — |
| BannerTypes | ❌ | ✅ | — | — |
| Banners | ❌ | ✅ | — | — |
| BoilerPlateParameters | ❌ | ✅ | — | — |
| BoilerPlates | ❌ | ✅ | — | — |
| CategoryPageBoilerPlatMaps | ❌ | ✅ | — | — |
| CustomerFeedBacks | ❌ | ✅ | — | — |
| CustomerFeedbackTypes | ❌ | ✅ | — | — |
| CustomerJustAsk | ❌ | ✅ | — | — |
| CustomerSupportTicket | ❌ | ✅ | — | — |
| DataListCultureDatas | ❌ | ✅ | — | — |
| DataListItemCultureDatas | ❌ | ✅ | — | — |
| DataListItems | ❌ | ✅ | — | — |
| DataLists | ❌ | ✅ | — | — |
| DeliveryTypeCategoryMaster | ❌ | ✅ | — | — |
| DeliveryTypeMaster | ❌ | ✅ | — | — |
| KnowHowOption | ❌ | ✅ | — | — |
| News | ❌ | ✅ | — | — |
| NewsTypes | ❌ | ✅ | — | — |
| NewsletterSubscription | ❌ | ✅ | — | — |
| PageBoilerplateMapParameterCultureDatas | ❌ | ✅ | — | — |
| PageBoilerplateMapParameters | ❌ | ✅ | — | — |
| PageBoilerplateMaps | ❌ | ✅ | — | — |
| PageTypes | ❌ | ✅ | — | — |
| Pages | ❌ | ✅ | — | — |
| PromotionBranchMaps | ❌ | ✅ | — | — |
| PromotionLogs | ❌ | ✅ | — | — |
| PromotionTypes | ❌ | ✅ | — | — |
| Promotions | ❌ | ✅ | — | — |
| SiteCountryMaps | ❌ | ✅ | — | — |
| Sites | ❌ | ✅ | — | — |
| SocialMedias | ❌ | ✅ | — | — |
| StaticContentDatas | ❌ | ✅ | — | — |
| StaticContentTypes | ❌ | ✅ | — | — |
| Subscriptions | ❌ | ✅ | — | — |
| TimeSlotMaster | ❌ | ✅ | — | — |
| TimeSlotOverRider | ❌ | ✅ | — | — |
| UserJobApplications | ❌ | ✅ | — | — |

## contents (2 tables, 0 identical)

Only tables with differences are listed.

| Table Name | in-remote? | in-local? | additional cols in remote | additional cols in local |
|---|:-:|:-:|---|---|
| ContentFiles | ❌ | ✅ | — | — |
| ContentTypes | ❌ | ✅ | — | — |

## hr (4 tables, 3 identical)

Only tables with differences are listed.

| Table Name | in-remote? | in-local? | additional cols in remote | additional cols in local |
|---|:-:|:-:|---|---|
| employees | ✅ | ✅ | drivinglicenseexpiry, drivinglicensenumber, drivinglicensetype, emergencycontact, vendorid | — |

## mutual (118 tables, 99 identical)

Only tables with differences are listed.

| Table Name | in-remote? | in-local? | additional cols in remote | additional cols in local |
|---|:-:|:-:|---|---|
| cockpit_trip_drops | ✅ | ❌ | — | — |
| cockpit_trip_exceptions | ✅ | ❌ | — | — |
| cockpit_trip_observations | ✅ | ❌ | — | — |
| cockpit_trip_temp_logs | ✅ | ❌ | — | — |
| cockpit_trips | ✅ | ❌ | — | — |
| fleet_availability | ✅ | ❌ | — | — |
| fleet_documents | ✅ | ❌ | — | — |
| fleet_locations | ✅ | ❌ | — | — |
| fleet_pricing | ✅ | ❌ | — | — |
| fleet_routes | ✅ | ❌ | — | — |
| fleet_temp_profiles | ✅ | ❌ | — | — |
| fleet_vehicle_categories | ✅ | ❌ | — | — |
| sales_enquiries | ✅ | ❌ | — | — |
| sales_enquiry_notes | ✅ | ❌ | — | — |
| sales_quote_history | ✅ | ❌ | — | — |
| sales_quote_trips | ✅ | ❌ | — | — |
| transport_alerts | ✅ | ❌ | — | — |
| transport_charge_rules | ✅ | ❌ | — | — |
| transport_rate_decisions | ✅ | ❌ | — | — |

## public (2 tables, 0 identical)

Only tables with differences are listed.

| Table Name | in-remote? | in-local? | additional cols in remote | additional cols in local |
|---|:-:|:-:|---|---|
| inventories | ❌ | ✅ | — | — |
| user_sessions | ❌ | ✅ | — | — |

## setting (39 tables, 38 identical)

Only tables with differences are listed.

| Table Name | in-remote? | in-local? | additional cols in remote | additional cols in local |
|---|:-:|:-:|---|---|
| ViewColumns_attachment_backup | ✅ | ❌ | — | — |
