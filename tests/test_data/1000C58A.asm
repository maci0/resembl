; ---- 1000C58A ----
?_1319:
    xor ebx, ebx
    lea esi, [esp+1CH]
?_1320: push edi
    push 1
    lea eax, [esi-4H]
    push 4
    push eax
    call ?_2085
    add esp, 16
    test eax, eax
    jz ?_1318
    push edi
    push 1
    push 4
    push esi
    call ?_2085
    add esp, 16
    test eax, eax
    jz ?_1318
    inc ebx
    add esi, 8
    cmp ebx, 6
    jl ?_1320
    mov edi, dword [esp+50H]
    mov eax, dword [edi+65H]
    test eax, eax
    jnz ?_1321
    push ?_5246
    push 60
    call ?_0640
    add esp, 8
    mov dword [edi+65H], eax
?_1321: mov edi, dword [edi+65H]
    mov ecx, 15
    lea esi, [esp+0CH]
    mov eax, 1
    rep movsd
    pop edi
    pop esi
    pop ebx
    add esp, 60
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
?_1322: push ebx
    push 32
    call ?_3022
    add esp, 4
    and eax, 0FFFFH
    mov edx, 32
?_1323: lea ecx, [eax+eax*2]
    lea ecx, [ecx+ecx*4]
    lea ecx, [eax+ecx*4]
    mov bl, byte [?_5253+ecx*4]
    test bl, bl
    jz ?_1324
    dec edx
    inc eax
    and eax, 1FH
    test edx, edx
    jnz ?_1323
    xor eax, eax
    pop ebx
    ret
