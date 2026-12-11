; ---- 1001B58B ----
?_3299:
    push ebx
    push esi
    mov esi, ?_5448
    push edi
    push esi
    push 1
    call ?_3368
    push esi
    call ?_3385
    mov edi, eax
    lea eax, [esp+20H]
    push eax
    push dword [esp+20H]
    push esi
    call ?_3442
    push esi
    push edi
    mov ebx, eax
    call ?_3391
    push esi
    push 1
    call ?_3372
    add esp, 40
    mov eax, ebx
    pop edi
    pop esi
    pop ebx
    ret
