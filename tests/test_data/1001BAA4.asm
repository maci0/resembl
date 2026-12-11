; ---- 1001BAA4 ----
?_3355:
    mov eax, dword [?_5814]
    push esi
    push 20
    test eax, eax
    pop esi
    jnz ?_3356
    mov eax, 512
    jmp ?_3357
?_3356: cmp eax, esi
    jge ?_3358
    mov eax, esi
?_3357: mov dword [?_5814], eax
?_3358: push 4
    push eax
    call ?_4172
    pop ecx
    mov dword [?_5812], eax
    test eax, eax
    pop ecx
    jnz ?_3359
    push 4
    push esi
    mov dword [?_5814], esi
    call ?_4172
    pop ecx
    mov dword [?_5812], eax
    test eax, eax
    pop ecx
    jnz ?_3359
    push 26
    call ?_3352
    pop ecx
?_3359: xor ecx, ecx
    mov eax, ?_5446
?_3360: mov edx, dword [?_5812]
    mov dword [ecx+edx], eax
    add eax, 32
    add ecx, 4
    cmp eax, ?_5452
    jl ?_3360
    xor ecx, ecx
    mov edx, ?_5447
?_3361: mov esi, ecx
    mov eax, ecx
    sar esi, 5
    and eax, 1FH
    mov esi, dword [?_5809+esi*4]
    lea eax, [eax+eax*8]
    mov eax, dword [esi+eax*4]
    cmp eax, -1
    jz ?_3362
    test eax, eax
    jnz ?_3363
?_3362: or dword [edx], 0FFFFFFFFH
?_3363: add edx, 32
    inc ecx
    cmp edx, ?_5450
    jl ?_3361
    pop esi
    ret
