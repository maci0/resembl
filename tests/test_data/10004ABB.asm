; ---- 10004ABB ----
?_0427:
    mov edx, dword [esp+18H]
    mov eax, dword [esp+48H]
    mov ecx, dword [esp+14H]
    mov dword [ebx+20H], edx
    mov dword [ebx+1CH], ebp
    mov esi, dword [eax]
    mov ebp, dword [eax+8H]
    mov dword [eax+4H], ecx
    mov ecx, dword [esp+10H]
    push -2
    mov edx, ecx
    mov dword [eax], ecx
    mov ecx, dword [esp+48H]
    sub edx, esi
    add ebp, edx
    push eax
    mov dword [eax+8H], ebp
    push ebx
    mov dword [ebx+34H], ecx
    call ?_0630
    add esp, 12
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 48
    ret
    nop
?_0428:
    dd ?_0350
    dd ?_0357
    dd ?_0360
    dd ?_0373
    dd ?_0376
    dd ?_0384
    dd ?_0397
    dd ?_0420
    dd ?_0424
    dd ?_0426
?_0429:
    dd ?_0354
    dd ?_0355
    dd ?_0356
    dd ?_0403
ALIGN 16
?_0430: push esi
    mov esi, dword [esp+0CH]
    push edi
    mov edi, dword [esp+0CH]
    push 0
    push esi
    push edi
    call ?_0336
    mov eax, dword [edi+28H]
    mov ecx, dword [esi+28H]
    push eax
    push ecx
    call near [esi+24H]
    mov edx, dword [edi+24H]
    mov eax, dword [esi+28H]
    push edx
    push eax
    call near [esi+24H]
    mov ecx, dword [esi+28H]
    push edi
    push ecx
    call near [esi+24H]
    add esp, 36
    xor eax, eax
    pop edi
    pop esi
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
