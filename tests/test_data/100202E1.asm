; ---- 100202E1 ----
?_4211:
    mov ecx, dword [esp+4H]
    push esi
    cmp ecx, dword [?_5811]
    push edi
    jnc ?_4216
    mov eax, ecx
    sar eax, 5
    lea edi, [?_5809+eax*4]
    mov eax, ecx
    and eax, 1FH
    lea esi, [eax+eax*8]
    mov eax, dword [edi]
    shl esi, 2
    add eax, esi
    test byte [eax+4H], 01H
    jz ?_4216
    cmp dword [eax], -1
    jz ?_4216
    cmp dword [?_5576], 1
    jnz ?_4215
    xor eax, eax
    sub ecx, eax
    jz ?_4213
    dec ecx
    jz ?_4212
    dec ecx
    jnz ?_4215
    push eax
    push -12
    jmp ?_4214
?_4212: push eax
    push -11
    jmp ?_4214
?_4213: push eax
    push -10
?_4214: call near [imp_SetStdHandle]
?_4215: mov eax, dword [edi]
    or dword [eax+esi], 0FFFFFFFFH
    xor eax, eax
    jmp ?_4217
?_4216: call ?_3107
    mov dword [eax], 9
    call ?_3108
    and dword [eax], 00H
    or eax, 0FFFFFFFFH
?_4217: pop edi
    pop esi
    ret
