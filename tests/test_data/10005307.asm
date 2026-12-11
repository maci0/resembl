; ---- 10005307 ----
?_0495:
    mov ecx, dword [esp+24H]
    mov eax, dword [esp+28H]
    mov dword [esi+20H], ecx
    mov dword [esi+1CH], ebx
    mov ebx, dword [edi]
    mov ecx, ebp
    mov dword [edi+4H], eax
    mov eax, dword [edi+8H]
    sub ecx, ebx
    push -2
    add eax, ecx
    push edi
    mov dword [edi+8H], eax
    mov dword [edi], ebp
    push esi
    mov dword [esi+34H], edx
    call ?_0630
    add esp, 12
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 16
    ret
    nop
?_0496:
    dd ?_0437
    dd ?_0441
    dd ?_0448
    dd ?_0451
    dd ?_0455
    dd ?_0458
    dd ?_0474
    dd ?_0490
    dd ?_0493
    dd ?_0494
ALIGN 16
?_0497: mov eax, dword [esp+4H]
    push eax
    mov eax, dword [esp+0CH]
    mov ecx, dword [eax+28H]
    push ecx
    call near [eax+24H]
    add esp, 8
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
