; ---- 10006280 ----
?_0617:
    push ecx
    push ebx
    mov ebx, dword [esp+2CH]
    push ebp
    push esi
    mov eax, dword [ebx+28H]
    push edi
    push 4
    push 288
    push eax
    mov dword [esp+1CH], 0
    call near [ebx+20H]
    mov edi, eax
    add esp, 12
    test edi, edi
    jnz ?_0618
    pop edi
    pop esi
    pop ebp
    mov eax, 4294967292
    pop ebx
    pop ecx
    ret
