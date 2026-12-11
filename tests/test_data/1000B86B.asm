; ---- 1000B86B ----
?_1225:
    lea eax, [ecx+ecx*2]
    mov ecx, dword [esp+4H]
    mov dword [?_5701+eax*8], ecx
    ret
    nop
    nop
    nop
    nop
    nop
    nop
?_1226: push ebx
    mov ebx, dword [esp+8H]
    push ebp
    push esi
    mov eax, dword [ebx]
    push edi
    push eax
    call ?_2817
    add esp, 4
    mov dword [esp+14H], eax
    test eax, eax
    jnz ?_1227
    pop edi
    pop esi
    pop ebp
    pop ebx
    ret
