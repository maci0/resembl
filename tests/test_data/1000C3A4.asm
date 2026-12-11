; ---- 1000C3A4 ----
?_1303:
    mov ecx, dword [esi+10H]
    mov dword [edi+eax*8+10H], ecx
    pop edi
    pop esi
    mov eax, 1
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
?_1304: mov eax, dword [esp+4H]
    mov ecx, dword [esp+8H]
    fld dword [eax+10H]
    fadd dword [ecx+4H]
    fcom dword [?_4921]
    fnstsw ax
    test ah, 41H
    jnz ?_1305
    fcom dword [?_4910]
    fnstsw ax
    test ah, 01H
    jz ?_1306
    fstp dword [ecx+4H]
    mov eax, 1
    ret
?_1305: fstp st0
    fld dword [?_4921]
    mov eax, 1
    fstp dword [ecx+4H]
    ret
