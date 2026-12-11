; ---- 10021298 ----
?_4398:
    push ebp
    mov ebp, esp
    push ecx
    push esi
    fwait
    fnstcw word [ebp-4H]
    push dword [ebp-4H]
    call ?_4400
    mov esi, eax
    mov eax, dword [ebp+0CH]
    not eax
    and esi, eax
    mov eax, dword [ebp+8H]
    and eax, dword [ebp+0CH]
    or esi, eax
    push esi
    call ?_4413
    pop ecx
    mov dword [ebp+0CH], eax
    pop ecx
    fldcw word [ebp+0CH]
    mov eax, esi
    pop esi
    leave
    ret
