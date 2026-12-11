; ---- 1001503D ----
?_2327:
    mov ebp, dword [esp+24H]
    mov dword [esp+10H], 0
    test ebp, ebp
    jle ?_2330
?_2328: mov eax, ebp
    mov ecx, dword [esp+10H]
    cdq
    sub eax, edx
    mov edx, dword [esp+20H]
    mov esi, eax
    xor edi, edi
    sar esi, 1
    sub ecx, esi
    lea ebx, [ecx+edx]
?_2329: mov edx, dword [esp+1CH]
    mov ecx, dword [esp+18H]
    mov eax, edi
    push ebx
    sub eax, esi
    add eax, edx
    push eax
    push ecx
    call ?_2318
    add esp, 12
    test eax, eax
    jnz ?_2326
    inc edi
    cmp edi, ebp
    jl ?_2329
    mov eax, dword [esp+10H]
    inc eax
    cmp eax, ebp
    mov dword [esp+10H], eax
    jl ?_2328
?_2330: pop edi
    pop esi
    pop ebp
    mov eax, 1
    pop ebx
    pop ecx
    ret
    nop
