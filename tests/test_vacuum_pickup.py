from lua_support import LuaCase


class VacuumPickupTests(LuaCase):
    def test_floor_only_skips_contained_items_but_collects_loaded_floor_items_intact(self):
        self.lua.execute('''
            ctx.pack={Tags='aegis.vacuum.looseonly'};G.jobs={};G.pending={}
            require('AegisVacuum.filters').install(G,E)
            assert(G.pickupTarget(item,ctx)==item)
            local cabinet={id='cabinet',type='Barotrauma.Item',Components={},HasAccess=item.HasAccess}
            item.ParentInventory={Owner=cabinet}
            assert(G.pickupTarget(item,ctx)==nil,'floor mode extracted cabinet contents')
            item.ParentInventory=nil
            item.children={{id='iron',Components={pick},AllowedSlots={'Any'},HasAccess=item.HasAccess}}
            assert(G.pickupTarget(item,ctx)==item,'floor mode rejected a dropped tool with fuel')
            item.children={};assert(G.pickupTarget(item,ctx)==item)
        ''')

    def test_floor_loaded_item_still_respects_aegis_exclusions_and_locks(self):
        self.lua.execute('''
            ctx.pack={Tags='aegis.vacuum.looseonly,aegis.vacuum.exclude.iron'};G.jobs={};G.pending={}
            require('AegisVacuum.filters').install(G,E)
            local child={id='iron',Components={pick},AllowedSlots={'Any'},HasAccess=item.HasAccess}
            item.children={child}
            assert(not G.pickupTarget(item,ctx),'excluded cargo was collected inside a floor container')
            ctx.pack.Tags='aegis.vacuum.looseonly';G.clearFilters()
            assert(G.pickupTarget(item,ctx)==item)
            child.ParentInventory={Locked=true}
            assert(not G.pickupTarget(item,ctx),'locked cargo was collected inside a floor container')
        ''')

    def setUp(self):
        super().setUp()
        self.lua.execute("""
            E={LuaUserData={IsTargetType=function(obj,name) return obj and obj.type==name end},
                Hook={Add=function() end}}
            G={patch=function() end}
            function G.id(item) return item.id end
            function G.is(item,id) return item.id==id end
            require('AegisVacuum.runtime').install(G,E)
            pick={Name='MeleeWeapon',type='Barotrauma.Items.Components.Pickable',
                CanBePicked=true,IsAttached=false,PickingTime=0}
            item={id='wrench',Components={pick},AllowedSlots={'Any'},HasAccess=function() return true end}
            G.children=function(i) return i.children or {} end
            ctx={owner={}}
        """)

    def test_subclasses_of_pickable_are_supported(self):
        self.lua.execute("assert(G.portable(item));assert(G.pickupTarget(item,ctx)==item)")

    def test_mined_bornite_can_be_collected_and_manually_stored_by_default(self):
        self.lua.execute("""
            item.ID=2;item.id='bornite';pick.Name='Holdable';pick.PickingTime=3.402823466e38
            local resource={Name='LevelResource',Attached=true}
            item.Components={resource,pick}
            pick.IsAttached=true
            ctx.owner.type='Barotrauma.Character'
            ctx.pack={Tags=''};ctx.valid=true;G.jobs={};G.pending={};G.reserved={}
            E.Entity={FindEntityByID=function(id) if id==item.ID then return item end end}
            G.insert=function(pack,ore) ore.ParentInventory={Owner=pack};return true end
            require('AegisVacuum.filters').install(G,E)
            require('AegisVacuum.manual').install(G,E)
            assert(not G.pickupTarget(item,ctx) and not G.safeStorageInput(item,ctx))

            -- Cutting detaches the ore, but the game keeps the sentinel picking time.
            resource.Attached=false;pick.IsAttached=false
            assert(G.pickupTarget(item,ctx)==item,'mined Bornite is skipped without an override')
            ctx.pack.Tags='aegis.vacuum.exclude.bornite'
            assert(not G.pickupTarget(item,ctx),'Ignore no longer applies after cutting')
            item.ParentInventory={Owner=ctx.owner,Locked=true}
            assert(not G.insertBatch(ctx,{item.ID}),'moved ore from a locked inventory')
            item.ParentInventory.Locked=false
            assert(G.insertBatch(ctx,{item.ID}) and item.ParentInventory.Owner==ctx.pack)
        """)

    def test_override_respects_attachment_access_and_red_pickup_rule(self):
        self.lua.execute("""
            item.id='sample';pick.PickingTime=3.402823466e38
            ctx.pack={Tags=''};G.jobs={};G.pending={}
            require('AegisVacuum.filters').install(G,E)
            assert(not G.safeStorageInput(item,ctx) and not G.pickupTarget(item,ctx))
            ctx.pack.Tags='aegis.vacuum.allow.sample'
            assert(G.safeStorageInput(item,ctx) and G.pickupTarget(item,ctx)==item)
            ctx.pack.Tags=ctx.pack.Tags..',aegis.vacuum.exclude.sample'
            assert(G.safeStorageInput(item,ctx) and not G.pickupTarget(item,ctx))
            pick.IsAttached=true;assert(not G.safeStorageInput(item,ctx))
            pick.IsAttached=false;item.ParentInventory={Locked=true};assert(not G.safeStorageInput(item,ctx))
            item.ParentInventory=nil;item.HasAccess=function() return false end;assert(not G.safeStorageInput(item,ctx))
        """)

    def test_locked_source_inventory_is_not_bypassed(self):
        self.lua.execute("""
            pick.Name='Holdable'
            local cabinet={id='cabinet',Components={},type='Barotrauma.Item',HasAccess=function() return true end}
            item.ParentInventory={Owner=cabinet,Locked=true}
            assert(G.pickupTarget(item,ctx)==nil)
            item.ParentInventory.Locked=false
            assert(G.pickupTarget(item,ctx)==item)
        """)

    def test_spare_vacuum_on_floor_is_collectable_but_active_one_is_not(self):
        self.lua.execute("""
            item.id='aegisvacuum';assert(G.pickupTarget(item,ctx)==item)
            ctx.vacuum=item;assert(G.pickupTarget(item,ctx)==nil)
        """)

    def test_pickable_door_with_inventory_slot_is_never_loot(self):
        self.lua.execute("""
            item.Components={pick,{Name='Door'}}
            assert(not G.portable(item))
            assert(G.pickupTarget(item,ctx)==nil)
        """)

    def test_items_without_real_inventory_slots_are_not_loot(self):
        self.lua.execute("""
            for _,slots in ipairs({{}, {'None'}, {0}, {'None',0}}) do
                item.AllowedSlots=slots;assert(not G.portable(item))
            end
            item.AllowedSlots=nil;assert(not G.portable(item))
            item.AllowedSlots={'RightHand, LeftHand'};assert(G.portable(item))
            item.AllowedSlots={'OuterClothes'};assert(G.portable(item))
        """)

    def test_connected_or_routed_wires_are_never_loot(self):
        self.lua.execute("""
            local wire={Name='Wire',Connections={},GetNodes=function() return {} end}
            item.Components={pick,wire}
            assert(G.portable(item))
            wire.Connections[0]={};assert(not G.portable(item))
            wire.Connections={[1]={}};assert(not G.portable(item))
            wire.Connections={};wire.GetNodes=function() return {{X=1,Y=2}} end
            assert(not G.portable(item))
        """)

    def test_wire_with_only_second_luacs_array_end_connected_is_not_loot(self):
        self.lua.execute("""
            item.Components={pick,{Name='Wire',Connections={[2]={}},GetNodes=function() return {} end}}
            assert(not G.portable(item),'LuaCs sparse second connection was missed')
            assert(G.pickupTarget(item,ctx)==nil)
        """)

    def test_filtered_bag_leaves_excluded_items_but_allows_other_contents(self):
        self.lua.execute("""
            local allow=item;allow.type='Barotrauma.Item'
            local excluded={id='iron',Components={pick},AllowedSlots={'Any'},HasAccess=item.HasAccess}
            local bag={id='duffelbag',type='Barotrauma.Item',Components={pick},AllowedSlots={'Any'},
                HasAccess=item.HasAccess,children={allow,excluded}}
            local inv={Owner=bag,Locked=false};allow.ParentInventory=inv;excluded.ParentInventory=inv
            ctx.pack={Tags='aegis.vacuum.exclude.iron'};G.jobs={};G.pending={}
            require('AegisVacuum.filters').install(G,E)
            assert(G.pickupTarget(bag,ctx)==nil,'filtered bag must remain on the floor')
            assert(G.pickupTarget(excluded,ctx)==nil,'excluded contents must stay in the bag')
            assert(G.pickupTarget(allow,ctx)==allow,'allowed contents were blocked by a sibling filter')
            inv.Locked=true;assert(G.pickupTarget(allow,ctx)==nil,'fallback bypassed locked bag')
            inv.Locked=false;bag.ParentInventory={Owner=ctx.owner};ctx.owner.type='Barotrauma.Character'
            assert(G.pickupTarget(allow,ctx)==nil,'fallback stole carried contents')
            bag.ParentInventory=nil;ctx.pack.Tags='';G.clearFilters()
            assert(G.pickupTarget(allow,ctx)==bag,'unfiltered container should remain intact')
        """)

    def test_portable_container_cannot_smuggle_structural_or_installed_contents(self):
        self.lua.execute("""
            local bad={id='hatch',Components={pick,{Name='Door'}},AllowedSlots={'Any'},HasAccess=item.HasAccess}
            item.children={bad};assert(G.pickupTarget(item,ctx)==nil)
            bad.Components={pick,{Name='Wire',Connections={[0]={}},GetNodes=function() return {} end}}
            assert(G.pickupTarget(item,ctx)==nil)
            bad.Components={pick};assert(G.pickupTarget(item,ctx)==item)
        """)

    def test_nested_locked_contents_cannot_be_taken_inside_a_container(self):
        self.lua.execute("""
            local child={id='iron',Components={pick},AllowedSlots={'Any'},HasAccess=item.HasAccess,
                ParentInventory={Locked=true}}
            item.children={child};assert(G.pickupTarget(item,ctx)==nil)
            child.ParentInventory.Locked=false;assert(G.pickupTarget(item,ctx)==item)
        """)

    def test_spare_pack_pages_are_audited_without_treating_them_as_loot(self):
        self.lua.execute("""
            local tool={id='wrench',Components={pick},AllowedSlots={'Any'},HasAccess=item.HasAccess}
            local page={id='aegisvacuumpage',Components={},children={tool},HasAccess=item.HasAccess}
            item.id='aegisvacuumpack';item.children={page}
            assert(G.pickupTarget(item,ctx)==item)
            tool.Components={pick,{Name='Door'}};assert(G.pickupTarget(item,ctx)==nil)
            tool.Components={pick,{Name='Wire',Connections={[0]={}},GetNodes=function() return {} end}}
            assert(G.pickupTarget(item,ctx)==nil)
            tool.Components={pick};page.OwnInventory={Locked=true};assert(G.pickupTarget(item,ctx)==nil)
            page.OwnInventory=nil;item.id='metalcrate';assert(G.pickupTarget(item,ctx)==nil)
        """)

    def test_locked_second_container_and_oversized_or_cyclic_trees_are_rejected(self):
        self.lua.execute("""
            item.Components={pick,{Name='ItemContainer',Inventory={Locked=true}}}
            assert(G.pickupTarget(item,ctx)==nil)
            item.Components={pick};item.children={}
            for i=1,256 do item.children[i]={id='iron',Components={pick},AllowedSlots={'Any'},HasAccess=item.HasAccess} end
            assert(G.pickupTarget(item,ctx)==nil)
            item.children={item};assert(G.pickupTarget(item,ctx)==nil)
        """)
