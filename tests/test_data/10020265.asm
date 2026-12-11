; ---- 10020265 ----
?_4204:
    mov ecx, dword [esp+4H]
    push esi
    cmp ecx, dword [?_5811]
    push edi
    jnc ?_4209
    mov eax, ecx
    sar eax, 5
    lea edi, [?_5809+eax*4]
    mov eax, ecx
    and eax, 1FH
    lea esi, [eax+eax*8]
    mov eax, dword [edi]
    shl esi, 2
    cmp dword [eax+esi], -1
    jnz ?_4209
    cmp dword [?_5576], 1
    push ebx
    mov ebx, dword [esp+14H]
    jnz ?_4208
    sub ecx, 0
    jz ?_4206
    dec ecx
    jz ?_4205
    dec ecx
    jnz ?_4208
    push ebx
    push -12
    jmp ?_4207
?_4205: push ebx
    push -11
    jmp ?_4207
?_4206: push ebx
    push -10
?_4207: call near [imp_SetStdHandle]
?_4208: mov eax, dword [edi]
    mov dword [eax+esi], ebx
    xor eax, eax
    pop ebx
    jmp ?_4210
?_4209: call ?_3107
    mov dword [eax], 9
    call ?_3108
    and dword [eax], 00H
    or eax, 0FFFFFFFFH
?_4210: pop edi
    pop esi
    ret
